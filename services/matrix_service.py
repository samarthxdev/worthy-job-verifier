"""
services/matrix_service.py
==========================
Phase 2 Risk × Fit Matrix Service for JobGuard.
Consumes:
- Stage 4 Job Safety Engine output (job_safety_score, risk_score, risk_level, trust_score)
- Stage 7 Candidate Match output (candidate_match_score, skill_match_score, experience_fit_score)
- Phase 1 Application Decision Engine output (verdict, application_score)

Provides ONE Authoritative Calculation producing:
- risk_level: HIGH RISK | LOW RISK
- fit_level: HIGH FIT | LOW FIT
- quadrant: AVOID | CHECK_FIRST | EXPLORE | APPLY (or FIT_UNAVAILABLE | SAFETY_INCOMPLETE)
- quadrant_label: AVOID | CHECK FIRST | EXPLORE | APPLY
- x_position: 0.0 - 100.0 (Candidate Fit %)
- y_position: 0.0 - 100.0 (Safety Score 0-100: 100 = Safe/Bottom, 0 = Risky/Top)
- css_coordinates: { left_percent, top_percent } for 1:1 frontend rendering.
"""

from typing import Dict, List, Any, Optional, Tuple
from .job_schema import JobAnalysisReport

# Documented Authoritative Matrix Thresholds
FIT_THRESHOLD_HIGH = 65.0      # Candidate Fit >= 65.0% is HIGH FIT, < 65.0% is LOW FIT
SAFETY_THRESHOLD_SAFE = 60.0   # Safety Score >= 60.0 is LOW RISK, < 60.0 is HIGH RISK

class RiskFitMatrixService:
    """Computes Risk × Fit Matrix coordinates, quadrant classification, and details."""

    def compute_matrix_position(
        self,
        job_report: JobAnalysisReport,
        match_result: Dict[str, Any],
        decision_report: Optional[Dict[str, Any]] = None,
        job_fields_status: Optional[Dict[str, str]] = None,
        resume_extraction_status: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:

        safety_info = job_report.safety_analysis
        trust_info = job_report.trust_analysis

        # 1. Extract raw Candidate Fit and Job Safety Score
        cand_fit_score = match_result.get('candidate_match_score', None)
        safety_score = safety_info.get('job_safety_score', None)
        raw_risk_level = safety_info.get('risk_level', 'LOW RISK')
        is_fake = safety_info.get('is_fake', False)

        # Handle missing data edge cases
        is_fit_missing = cand_fit_score is None or (resume_extraction_status and resume_extraction_status.get('skills') == 'MISSING')
        is_safety_missing = safety_score is None

        fit_val = float(cand_fit_score) if not is_fit_missing else 50.0
        safe_val = float(safety_score) if not is_safety_missing else 50.0

        # 2. Determine Risk Level & Fit Level
        is_high_risk = is_fake or raw_risk_level == "HIGH RISK" or safe_val < SAFETY_THRESHOLD_SAFE
        risk_level = "HIGH RISK" if is_high_risk else "LOW RISK"

        is_high_fit = fit_val >= FIT_THRESHOLD_HIGH
        fit_level = "HIGH FIT" if is_high_fit else "LOW FIT"

        # 3. Classify Quadrant
        quadrant_key, quadrant_label, quadrant_desc = self._classify_quadrant(
            risk_level=risk_level,
            fit_level=fit_level,
            is_fit_missing=is_fit_missing,
            is_safety_missing=is_safety_missing
        )

        # 4. Compute Visual Coordinates (CSS Percentages)
        # Authoritative Visual Canvas Layout:
        # X-axis: Candidate Fit (0% = Left / Low Fit, 100% = Right / High Fit)
        # Y-axis: Risk Level (Top Region = High Risk [CSS top 0%-50%], Bottom Region = Low Risk [CSS top 50%-100%])
        #
        # Mapping formula:
        # X_CSS (left%) = fit_val (0 - 100)
        # Y_CSS (top%)  = 100 - safe_val (Safety Score 100 -> top% 0 [Bottom/Low Risk], Safety Score 0 -> top% 100 [Top/High Risk])
        # Wait: Safety Score 100 (Safe) -> top% 100 - 100 = 0% (Top region). BUT Low Risk is at the BOTTOM!
        # Therefore:
        # High Risk (Safety = 0..59) -> Needs to map to CSS top% = 0%..49% (Top half of box)
        # Low Risk  (Safety = 60..100) -> Needs to map to CSS top% = 50%..100% (Bottom half of box)
        #
        # Inverse Mapping Formula for CSS `top`:
        # When Safety = 0 (Highest Risk) -> CSS top = 10% (near top edge)
        # When Safety = 50 (High Risk border) -> CSS top = 35% (center of top half)
        # When Safety = 60 (Low Risk border)  -> CSS top = 65% (center of bottom half)
        # When Safety = 100 (Lowest Risk) -> CSS top = 90% (near bottom edge)
        
        if safe_val < SAFETY_THRESHOLD_SAFE:
            # High Risk half (Safety 0 to 59.9 -> CSS top 10% to 45%)
            top_pct = 10.0 + ((59.9 - safe_val) / 59.9) * 35.0
        else:
            # Low Risk half (Safety 60 to 100 -> CSS top 55% to 90%)
            top_pct = 55.0 + ((100.0 - safe_val) / 40.0) * 35.0

        left_pct = fit_val # 0 to 100 maps left to right

        css_left_percent = round(max(8.0, min(92.0, left_pct)), 2)
        css_top_percent = round(max(8.0, min(92.0, top_pct)), 2)

        # 5. Build Explanation Text
        explanation = self._generate_matrix_explanation(
            quadrant_key=quadrant_key,
            fit_val=fit_val,
            safe_val=safe_val,
            risk_level=risk_level,
            is_fit_missing=is_fit_missing
        )

        # 6. Build Detail Panel Breakdown
        detail_panel = {
            "job_title": job_report.job_info.get('job_title', 'Analyzed Job Opportunity'),
            "company_name": job_report.job_info.get('company_name', 'Tech Company'),
            "risk_score": safety_info.get('risk_score', 0),
            "risk_level": risk_level,
            "job_safety_score": safe_val if not is_safety_missing else "Assessment Incomplete",
            "trust_score": trust_info.get('trust_score', 100),
            "key_safety_signals": safety_info.get('red_flags', []),
            "candidate_match_score": fit_val if not is_fit_missing else "Fit Unavailable",
            "skill_match_score": match_result.get('skill_match_score', 0),
            "experience_fit_score": match_result.get('experience_fit_score', 0),
            "phase1_verdict": decision_report.get('verdict') if decision_report else "N/A",
            "phase1_application_score": decision_report.get('application_score') if decision_report else 0,
            "matrix_explanation": explanation
        }

        return {
            "risk_level": risk_level,
            "fit_level": fit_level,
            "quadrant": quadrant_key,
            "quadrant_key": quadrant_key,
            "quadrant_label": quadrant_label,
            "quadrant_description": quadrant_desc,
            "x_position": fit_val,
            "y_position": safe_val,
            "css_coordinates": {
                "left_percent": css_left_percent,
                "top_percent": css_top_percent
            },
            "thresholds": {
                "fit_high_min": FIT_THRESHOLD_HIGH,
                "safety_safe_min": SAFETY_THRESHOLD_SAFE
            },
            "data_completeness": {
                "is_fit_missing": is_fit_missing,
                "is_safety_missing": is_safety_missing,
                "status_note": "Candidate fit unavailable — analyze resume to calculate fit" if is_fit_missing else "Full Analysis"
            },
            "detail_panel": detail_panel
        }

    def _classify_quadrant(
        self, risk_level: str, fit_level: str,
        is_fit_missing: bool, is_safety_missing: bool
    ) -> Tuple[str, str, str]:

        if is_fit_missing:
            return (
                "FIT_UNAVAILABLE",
                "FIT UNAVAILABLE",
                "Candidate profile incomplete. Upload or analyze a resume to calculate fit."
            )

        if is_safety_missing:
            return (
                "SAFETY_INCOMPLETE",
                "SAFETY ASSESSMENT INCOMPLETE",
                "Safety signals insufficient to verify job authenticity."
            )

        is_high_risk = risk_level == "HIGH RISK"
        is_high_fit = fit_level == "HIGH FIT"

        # 1. HIGH RISK + LOW FIT -> AVOID (Top-Left)
        if is_high_risk and not is_high_fit:
            return (
                "AVOID",
                "AVOID",
                "The opportunity presents high safety risk and candidate fit is low."
            )

        # 2. HIGH RISK + HIGH FIT -> CHECK FIRST (Top-Right)
        elif is_high_risk and is_high_fit:
            return (
                "CHECK_FIRST",
                "CHECK FIRST",
                "Your profile is a strong match, but the opportunity has significant safety risks. Verify employer before applying."
            )

        # 3. LOW RISK + LOW FIT -> EXPLORE (Bottom-Left)
        elif not is_high_risk and not is_high_fit:
            return (
                "EXPLORE",
                "EXPLORE",
                "The opportunity appears reasonably safe, but candidate match is currently low. Explore missing skill requirements."
            )

        # 4. LOW RISK + HIGH FIT -> APPLY (Bottom-Right)
        else:
            return (
                "APPLY",
                "APPLY",
                "The opportunity appears reasonably safe and the candidate is a strong match."
            )

    def _generate_matrix_explanation(
        self, quadrant_key: str, fit_val: float,
        safe_val: float, risk_level: str,
        is_fit_missing: bool
    ) -> str:
        if is_fit_missing:
            return "Candidate fit is currently unavailable. Upload a resume to visualize your position on the matrix."

        if quadrant_key == "APPLY":
            return f"Positioned in <strong>APPLY</strong> quadrant (Low Risk & High Fit): Candidate match is strong ({fit_val:.0f}%) and job safety is high ({safe_val:.0f}/100)."
        elif quadrant_key == "EXPLORE":
            return f"Positioned in <strong>EXPLORE</strong> quadrant (Low Risk & Low Fit): The listing is safe ({safe_val:.0f}/100 safety score), but qualification fit is moderate ({fit_val:.0f}%)."
        elif quadrant_key == "CHECK_FIRST":
            return f"Positioned in <strong>CHECK FIRST</strong> quadrant (High Risk & High Fit): Candidate match is strong ({fit_val:.0f}%), but safety risk is HIGH ({safe_val:.0f}/100 safety score). Verify employer first!"
        else: # AVOID
            return f"Positioned in <strong>AVOID</strong> quadrant (High Risk & Low Fit): Opportunity has HIGH SAFETY RISK ({safe_val:.0f}/100 safety score) and low candidate fit ({fit_val:.0f}%)."
