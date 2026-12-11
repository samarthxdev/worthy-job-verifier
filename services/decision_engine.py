"""
services/decision_engine.py
===========================
Phase 1 "Should I Apply?" Decision Engine for JobGuard.
Consumes:
- Stage 4 Job Safety Engine (Fraud Prob, Trust Score, Risk Level, Red Flags, Positive Signals)
- Stage 5 Salary Intelligence (Advertised vs Expected, Anomaly, Positioning)
- Stage 6 Resume Intelligence (Candidate Profile, Extraction Confidence)
- Stage 7 Candidate ↔ Job Matching (Skill Match, Missing Skills, Experience Fit, Education Fit)

Outputs:
- Single Verdict: 🟢 WORTH APPLYING | 🟡 APPLY WITH CAUTION | 🔴 DO NOT APPLY
- Application Score: 0 - 100
- 4 Key Dimensions: Trust, Salary Score, Candidate Fit, Experience Fit
- Evidence-based Reasons ("Why?")
- What We Found (Positives, Warnings, Missing Info)
- Actionable Next Steps ("What Would Change My Decision?")
- Analysis Confidence: High | Medium | Limited
"""

from typing import Dict, List, Any, Optional
from .job_schema import JobAnalysisReport
from .candidate_schema import CandidateProfile, normalize_skill

class ApplicationDecisionEngine:
    """Central decision engine determining if a user should apply to a job opportunity."""

    def evaluate_decision(
        self,
        job_report: JobAnalysisReport,
        match_result: Dict[str, Any],
        candidate_profile: Optional[Dict[str, Any]] = None,
        job_fields_status: Optional[Dict[str, str]] = None,
        resume_extraction_status: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:

        safety_info = job_report.safety_analysis
        trust_info = job_report.trust_analysis
        salary_info = job_report.salary_analysis
        rule_info = job_report.rule_analysis

        cand_match_score = match_result.get('candidate_match_score', 80)
        skill_match_score = match_result.get('skill_match_score', 80)
        exp_fit_score = match_result.get('experience_fit_score', 80)
        edu_fit_score = match_result.get('education_fit_score', 80)
        matched_skills = match_result.get('matched_skills', [])
        missing_skills = match_result.get('missing_skills', [])

        job_safety_score = safety_info.get('job_safety_score', 100)
        risk_score = safety_info.get('risk_score', 0)
        risk_level = safety_info.get('risk_level', 'LOW RISK')
        is_fake = safety_info.get('is_fake', False)
        trust_score = trust_info.get('trust_score', 100)

        # 1. Salary Dimension Score Calculation (0 - 100)
        salary_score = self._calculate_salary_score(salary_info)

        # 2. Determine Overall Application Score with Guardrails
        # Four Key Dimensions: Trust, Salary Score, Candidate Fit, Experience Fit
        resume_missing = bool(
            resume_extraction_status and
            resume_extraction_status.get('skills') == 'MISSING' and
            resume_extraction_status.get('experience') == 'MISSING'
        )
        if resume_missing:
            raw_weighted_score = int(round((trust_score * 0.60) + (salary_score * 0.40)))
        else:
            raw_weighted_score = int(round(
                (trust_score * 0.30) +
                (salary_score * 0.20) +
                (cand_match_score * 0.30) +
                (exp_fit_score * 0.20)
            ))

        # 3. Apply Safety & Opportunity Guardrails
        verdict, final_app_score, guardrail_triggered, guardrail_reason = self._apply_guardrails(
            raw_weighted_score=raw_weighted_score,
            job_safety_score=job_safety_score,
            risk_level=risk_level,
            is_fake=is_fake,
            cand_match_score=75 if resume_missing else cand_match_score,
            salary_info=salary_info
        )

        # 4. Synthesize 4 Key Dimensions
        dimensions = {
            "trust": trust_score,
            "salary": salary_score,
            "your_fit": cand_match_score,
            "experience": exp_fit_score
        }

        # 5. Generate Evidence-Based Reasons ("Why?")
        reasons_why = self._generate_why_reasons(
            verdict=verdict,
            safety_info=safety_info,
            salary_info=salary_info,
            match_result=match_result,
            matched_skills=matched_skills,
            missing_skills=missing_skills
        )

        # 6. Generate "What We Found" Breakdown
        what_we_found = self._generate_what_we_found(
            job_report=job_report,
            match_result=match_result,
            candidate_profile=candidate_profile
        )

        # 7. Generate "What Would Change My Decision?" Actionable Steps
        actionable_steps = self._generate_actionable_steps(
            verdict=verdict,
            safety_info=safety_info,
            salary_info=salary_info,
            missing_skills=missing_skills,
            candidate_profile=candidate_profile
        )

        # 8. Compute Analysis Confidence (High / Medium / Limited)
        analysis_confidence, confidence_notes = self._determine_analysis_confidence(
            job_fields_status=job_fields_status,
            resume_extraction_status=resume_extraction_status,
            salary_info=salary_info
        )

        return {
            "verdict": verdict,
            "application_score": final_app_score,
            "dimensions": dimensions,
            "reasons_why": reasons_why,
            "what_we_found": what_we_found,
            "actionable_steps": actionable_steps,
            "analysis_confidence": analysis_confidence,
            "confidence_notes": confidence_notes,
            "guardrail_triggered": guardrail_triggered,
            "guardrail_reason": guardrail_reason
        }

    def _calculate_salary_score(self, salary_info: Dict[str, Any]) -> int:
        """Calculates 0-100 score for Salary dimension."""
        if not salary_info or not salary_info.get('salary_disclosed'):
            return 80  # Neutral score if undisclosed (don't penalize)
        
        tier = salary_info.get('deviation_tier', 'WITHIN_RANGE')
        if tier == 'WITHIN_RANGE':
            return 90
        elif tier == 'ABOVE_EXPECTED':
            return 95
        elif tier == 'BELOW_EXPECTED':
            return 60
        elif tier == 'SIGNIFICANT_ANOMALY':
            return 30
        return 75

    def _apply_guardrails(
        self, raw_weighted_score: int, job_safety_score: int,
        risk_level: str, is_fake: bool, cand_match_score: int,
        salary_info: Dict[str, Any]
    ) -> Tuple[str, int, bool, Optional[str]]:
        """
        Prioritizes Safety as a Guardrail over match scores.
        """
        # Guardrail 1: Severe Fraud / High Safety Risk
        if is_fake or risk_level == "HIGH RISK" or job_safety_score < 40:
            verdict = "🔴 DO NOT APPLY"
            app_score = min(30, job_safety_score)
            reason = "Critical safety risk or fraud flags detected. Safety guardrail activated to prevent scam exposure."
            return verdict, app_score, True, reason

        # Guardrail 2: Salary Anomaly Risk
        if salary_info and salary_info.get('is_anomaly'):
            if cand_match_score >= 70:
                verdict = "🟡 APPLY WITH CAUTION"
                app_score = min(65, raw_weighted_score)
                reason = "Significant salary anomaly detected. Advertised pay is unrealistically high compared to market norms."
                return verdict, app_score, True, reason

        # Tier 1: 🟢 WORTH APPLYING
        if cand_match_score >= 70 and job_safety_score >= 70:
            verdict = "🟢 WORTH APPLYING"
            app_score = max(75, raw_weighted_score)
            return verdict, app_score, False, None

        # Tier 2: 🟡 APPLY WITH CAUTION
        elif cand_match_score >= 45 and job_safety_score >= 50:
            verdict = "🟡 APPLY WITH CAUTION"
            app_score = max(50, min(74, raw_weighted_score))
            return verdict, app_score, False, None

        # Tier 3: 🔴 DO NOT APPLY (Low Match)
        else:
            verdict = "🔴 DO NOT APPLY"
            app_score = min(45, cand_match_score)
            reason = "Significant qualification or experience gap identified."
            return verdict, app_score, False, reason

    def _generate_why_reasons(
        self, verdict: str, safety_info: Dict[str, Any],
        salary_info: Dict[str, Any], match_result: Dict[str, Any],
        matched_skills: List[str], missing_skills: List[str]
    ) -> List[str]:
        reasons = []
        cand_match = match_result.get('candidate_match_score', 0)
        exp_score = match_result.get('experience_fit_score', 0)
        trust_score = safety_info.get('job_safety_score', 100)

        if "WORTH APPLYING" in verdict:
            if matched_skills:
                reasons.append(f"Your core skills match key job requirements ({len(matched_skills)} matched).")
            if exp_score >= 80:
                reasons.append("Your work experience falls within the requested range.")
            if salary_info.get('salary_disclosed'):
                reasons.append(f"The advertised salary ({salary_info.get('advertised_salary_lpa', '')}) is aligned with model estimates.")
            if trust_score >= 80:
                reasons.append("No major fraud indicators were detected; company credentials verified.")

        elif "APPLY WITH CAUTION" in verdict:
            if safety_info.get('risk_level') != 'LOW RISK':
                reasons.append("Recruiter credentials or domain could not be fully verified.")
            if salary_info.get('is_anomaly'):
                reasons.append("Advertised salary is significantly above the expected market range.")
            if missing_skills:
                reasons.append(f"Missing core technical skills: {', '.join(missing_skills[:3])}.")
            if cand_match >= 70:
                reasons.append(f"Your overall candidate fit is strong ({cand_match}% match).")

        else: # DO NOT APPLY
            if safety_info.get('is_fake') or safety_info.get('risk_level') == 'HIGH RISK':
                reasons.append("Severe security red flags or payment demands detected.")
            if cand_match < 50:
                reasons.append(f"Low qualification alignment ({cand_match}% candidate match score).")
            if exp_score < 60:
                reasons.append("Significant experience requirement gap identified.")

        if not reasons:
            reasons.append("Evaluated against safety signals, salary intelligence, and candidate qualifications.")

        return reasons

    def _generate_what_we_found(
        self, job_report: JobAnalysisReport,
        match_result: Dict[str, Any],
        candidate_profile: Optional[Dict[str, Any]]
    ) -> Dict[str, List[str]]:

        safety_info = job_report.safety_analysis
        salary_info = job_report.salary_analysis

        positives = safety_info.get('positive_signals', [])
        if match_result.get('matched_skills'):
            positives.append(f"Skills matched: {', '.join(match_result['matched_skills'][:4])}")

        warnings = list(safety_info.get('red_flags', []))
        if warnings == ["No major security red flags detected. Listing parameters appear normal."]:
            warnings = []

        missing_info = []
        if not salary_info.get('salary_disclosed'):
            missing_info.append("Employer salary not disclosed in job posting.")
        if match_result.get('education_status') and "Not Disclosed" in match_result['education_status']:
            missing_info.append("Education information was not available on candidate resume.")
        if not candidate_profile or not candidate_profile.get('skills'):
            missing_info.append("No technical skills detected in candidate profile.")

        return {
            "positives": positives if positives else ["Standard job parameters observed."],
            "warnings": warnings,
            "missing_info": missing_info
        }

    def _generate_actionable_steps(
        self, verdict: str, safety_info: Dict[str, Any],
        salary_info: Dict[str, Any], missing_skills: List[str],
        candidate_profile: Optional[Dict[str, Any]]
    ) -> List[str]:

        steps = []
        if "DO NOT APPLY" in verdict or safety_info.get('risk_level') == 'HIGH RISK':
            steps.append("Verify the recruiter through the company's official corporate website.")
            steps.append("Confirm that no application fee or deposit is requested.")
            steps.append("Check if the job listing exists on the company's official careers portal.")

        elif "APPLY WITH CAUTION" in verdict:
            steps.append("Independently confirm company domain and recruiter identity on LinkedIn.")
            if salary_info.get('is_anomaly'):
                steps.append("Verify total compensation structure during initial screening call.")

        if missing_skills:
            top_missing = missing_skills[0]
            steps.append(f"If you possess '{top_missing}' skill, update your resume to include it explicitly.")

        if not steps:
            steps.append("Prepare your resume and apply directly through the official corporate portal.")

        return steps

    def _determine_analysis_confidence(
        self, job_fields_status: Optional[Dict[str, str]],
        resume_extraction_status: Optional[Dict[str, str]],
        salary_info: Dict[str, Any]
    ) -> Tuple[str, List[str]]:

        notes = []
        missing_count = 0

        if job_fields_status:
            for field, st in job_fields_status.items():
                if st == 'MISSING':
                    missing_count += 1
            if missing_count >= 4:
                notes.append("Multiple job description fields were missing or defaulted.")

        if resume_extraction_status:
            if resume_extraction_status.get('skills') == 'MISSING':
                missing_count += 2
                notes.append("Skills section was missing or unreadable in resume.")
            if resume_extraction_status.get('pdf_extraction_method') == 'OCR_FALLBACK':
                notes.append("Resume was parsed using OCR image fallback.")

        if not salary_info.get('salary_disclosed'):
            notes.append("Advertised salary was not disclosed by employer.")

        if missing_count >= 4:
            return "Limited", notes if notes else ["Limited input data available."]
        elif missing_count >= 2:
            return "Medium", notes if notes else ["Some parameters inferred from defaults."]
        else:
            return "High", ["Complete job parameters and candidate profile verified."]
