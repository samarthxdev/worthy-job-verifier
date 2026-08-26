"""
services/explanation_engine.py
==============================
Phase 3 Evidence-Based Explanations Engine for JobGuard.
Consumes structured outputs from:
- Stage 4 Job Safety Engine & Rule Engine
- Stage 5 Salary Intelligence Engine
- Stage 6 Resume Intelligence Engine
- Stage 7 Candidate Matching Engine
- Phase 1 "Should I Apply?" Decision Engine
- Phase 2 Risk × Fit Matrix Service

Produces a fully structured, traceable, prioritized list of Evidence Items and Synthesis Explanations.
Strict Rules:
1. No hallucinated evidence (every item traces to an actual input/field/signal).
2. Missing information is never treated as negative evidence.
3. Contradictory signals (e.g. High Fit + High Risk) are highlighted transparently.
4. Controlled Severities: CRITICAL | WARNING | POSITIVE | NEUTRAL | UNKNOWN.
5. Traceability metadata (Source, Field, Value) attached to every Evidence Item.
"""

from typing import Dict, List, Any, Optional
from .job_schema import JobAnalysisReport

class ExplanationItem:
    """Dataclass-like dict helper representing a single evidence item with full traceability."""
    def __init__(
        self,
        category: str,       # 'safety' | 'salary' | 'fit' | 'experience'
        severity: str,       # 'CRITICAL' | 'WARNING' | 'POSITIVE' | 'NEUTRAL' | 'UNKNOWN'
        title: str,
        description: str,
        source: str,         # 'Job Description' | 'Resume' | 'Salary Engine' | 'Safety Engine'
        field: str,
        value: Any,
        why_it_matters: Optional[str] = None
    ):
        self.category = category
        self.severity = severity
        self.title = title
        self.description = description
        self.source = source
        self.field = field
        self.value = value
        self.why_it_matters = why_it_matters

    def to_dict(self) -> Dict[str, Any]:
        return {
            "category": self.category,
            "severity": self.severity,
            "title": self.title,
            "description": self.description,
            "source": self.source,
            "field": self.field,
            "value": self.value,
            "why_it_matters": self.why_it_matters
        }

class ExplanationEngineService:
    """Synthesizes structured evidence items and evidence-backed explanations."""

    def generate_explanations(
        self,
        job_report: JobAnalysisReport,
        match_result: Dict[str, Any],
        decision_report: Dict[str, Any],
        matrix_data: Dict[str, Any],
        candidate_profile: Optional[Dict[str, Any]] = None,
        job_fields_status: Optional[Dict[str, str]] = None,
        resume_extraction_status: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:

        evidence_items: List[Dict[str, Any]] = []

        safety_info = job_report.safety_analysis
        rule_info = job_report.rule_analysis
        salary_info = job_report.salary_analysis
        job_info = job_report.job_info

        # --- 1. SAFETY & TRUST EVIDENCE (Stage 4) ---
        # Critical / Negative Safety Signals
        risk_flags = rule_info.get('risk_flags', [])
        for flag in risk_flags:
            code = flag.get('code', '')
            sev = flag.get('severity', 'WARNING')
            if sev not in ['CRITICAL', 'WARNING']:
                sev = 'WARNING'

            msg = flag.get('message', '')
            why_matters = None
            field_name = code.lower()
            val = "Detected"

            if code == "APPLICATION_FEE":
                why_matters = "Applicants are being asked to pay money before assessment or hiring, which is a major scam indicator."
                field_name = "application_fee"
                val = job_info.get('application_fee', 'Yes')
            elif code == "PUBLIC_EMAIL_DOMAIN":
                why_matters = "Legitimate corporate recruiters almost universally use verified company domain emails rather than free webmail."
                field_name = "email_domain"
                val = job_info.get('email_domain', 'free email')
            elif code == "MISSING_WEBSITE":
                why_matters = "Lack of an official corporate domain makes employer identity unverifiable."
                field_name = "has_website"
                val = "Missing"
            elif code == "SALARY_ANOMALY":
                why_matters = "Unrealistically inflated salary offers are frequently used to lure candidates into advance-fee scams."
                field_name = "salary_anomaly"
                val = salary_info.get('advertised_salary_lpa', 'Anomaly')

            evidence_items.append(ExplanationItem(
                category="safety",
                severity=sev,
                title=code.replace('_', ' ').title(),
                description=msg,
                source="Safety Engine",
                field=field_name,
                value=val,
                why_it_matters=why_matters
            ).to_dict())

        # Positive Safety Signals
        if job_info.get('has_website') in [1, 'Yes']:
            evidence_items.append(ExplanationItem(
                category="safety",
                severity="POSITIVE",
                title="Official Website Verified",
                description="The listing provides an official corporate website link for employer verification.",
                source="Job Description",
                field="has_website",
                value="Yes",
                why_it_matters="Confirmed web presence supports company credibility."
            ).to_dict())

        if job_info.get('application_fee') in [0, 'No']:
            evidence_items.append(ExplanationItem(
                category="safety",
                severity="POSITIVE",
                title="No Application Fee",
                description="No payment or processing fee requested (Standard legitimate recruitment practice).",
                source="Job Description",
                field="application_fee",
                value="No",
                why_it_matters="Standard hiring procedures do not charge candidates."
            ).to_dict())

        # Missing Safety Signal handling (Non-penalizing)
        if job_info.get('has_website') in [0, 'No', None] and not any(e['title'] == 'Missing Website' for e in evidence_items):
            evidence_items.append(ExplanationItem(
                category="safety",
                severity="NEUTRAL",
                title="Company Website Not Identified",
                description="Company website URL was not explicitly extracted from the job posting.",
                source="Job Description",
                field="has_website",
                value="Not Disclosed",
                why_it_matters="Missing website does not prove fraud, but requires manual employer verification."
            ).to_dict())

        # --- 2. SALARY INTELLIGENCE EVIDENCE (Stage 5) ---
        if salary_info.get('salary_disclosed'):
            adv_str = salary_info.get('advertised_salary_lpa', '')
            exp_str = salary_info.get('expected_range_lpa', '')
            tier = salary_info.get('deviation_tier', 'WITHIN_RANGE')

            if tier == 'WITHIN_RANGE':
                evidence_items.append(ExplanationItem(
                    category="salary",
                    severity="POSITIVE",
                    title="Salary Aligned with Market",
                    description=f"Advertised salary ({adv_str}) is within the model's expected range ({exp_str}).",
                    source="Salary Engine",
                    field="advertised_salary",
                    value=adv_str,
                    why_it_matters="Compensation reflects standard industry expectations for this position."
                ).to_dict())
            elif tier == 'SIGNIFICANT_ANOMALY':
                evidence_items.append(ExplanationItem(
                    category="salary",
                    severity="WARNING",
                    title="Salary Mismatch / Anomaly",
                    description=f"Advertised compensation ({adv_str}) is significantly above the model's expected range ({exp_str}).",
                    source="Salary Engine",
                    field="advertised_salary",
                    value=adv_str,
                    why_it_matters="Unusually high compensation may indicate high commission-only roles or misleading offers."
                ).to_dict())
            elif tier == 'BELOW_EXPECTED':
                evidence_items.append(ExplanationItem(
                    category="salary",
                    severity="NEUTRAL",
                    title="Salary Below Market Average",
                    description=f"Advertised salary ({adv_str}) is below the model's baseline estimation ({exp_str}).",
                    source="Salary Engine",
                    field="advertised_salary",
                    value=adv_str,
                    why_it_matters="Lower compensation may indicate entry-level positioning or non-monetary perks."
                ).to_dict())
        else:
            # Undisclosed salary is NEUTRAL, not negative!
            evidence_items.append(ExplanationItem(
                category="salary",
                severity="NEUTRAL",
                title="Salary Not Disclosed",
                description="Employer did not disclose salary information in the job posting.",
                source="Job Description",
                field="salary",
                value="Undisclosed",
                why_it_matters="Many legitimate employers omit salary figures from initial job descriptions."
            ).to_dict())

        # --- 3. CANDIDATE FIT EVIDENCE (Stage 7) ---
        cand_match_score = match_result.get('candidate_match_score', 0)
        matched_skills = match_result.get('matched_skills', [])
        missing_skills = match_result.get('missing_skills', [])
        exp_score = match_result.get('experience_fit_score', 0)
        edu_status = match_result.get('education_status', '')

        if matched_skills:
            evidence_items.append(ExplanationItem(
                category="fit",
                severity="POSITIVE",
                title="Matched Technical Skills",
                description=f"Your profile matched {len(matched_skills)} required skill(s): {', '.join(matched_skills)}.",
                source="Candidate Profile",
                field="skills",
                value=matched_skills,
                why_it_matters="Technical skill alignment demonstrates direct readiness for job responsibilities."
            ).to_dict())

        if missing_skills:
            evidence_items.append(ExplanationItem(
                category="fit",
                severity="WARNING" if len(missing_skills) >= 3 else "NEUTRAL",
                title="Missing Technical Requirements",
                description=f"Skill requirements not detected in your resume: {', '.join(missing_skills[:4])}.",
                source="Candidate Profile",
                field="missing_skills",
                value=missing_skills,
                why_it_matters="Adding these skills (if possessed) to your resume will improve your candidate fit score."
            ).to_dict())

        if exp_score >= 80:
            evidence_items.append(ExplanationItem(
                category="fit",
                severity="POSITIVE",
                title="Experience Requirement Satisfied",
                description=f"Your experience level aligns with the requested '{job_info.get('experience', 'Level')}' requirement.",
                source="Candidate Profile",
                field="years_of_experience",
                value=f"Fit Score {exp_score}/100",
                why_it_matters="Meets employer baseline experience expectations."
            ).to_dict())

        if "Not Disclosed" in edu_status:
            evidence_items.append(ExplanationItem(
                category="fit",
                severity="NEUTRAL",
                title="Education Information Not Disclosed",
                description="Education history was not explicitly detected on candidate resume.",
                source="Candidate Profile",
                field="education",
                value="Not Disclosed",
                why_it_matters="Undisclosed education is evaluated as neutral rather than a negative qualification penalty."
            ).to_dict())

        # --- 4. PRIORITIZE EVIDENCE ITEMS ---
        # Ordering: CRITICAL -> WARNING -> POSITIVE -> NEUTRAL
        sev_rank = {'CRITICAL': 1, 'WARNING': 2, 'POSITIVE': 3, 'NEUTRAL': 4, 'UNKNOWN': 5}
        sorted_evidence = sorted(evidence_items, key=lambda x: sev_rank.get(x['severity'], 5))

        # --- 5. SYNTHESIZE CONTRADICTORY & HIGHLIGHT SUMMARY ---
        # Handles High Fit + High Risk contradictory signals clearly
        fit_level = matrix_data.get('fit_level', 'HIGH FIT')
        risk_level = matrix_data.get('risk_level', 'LOW RISK')
        quadrant = matrix_data.get('quadrant', 'APPLY')

        if risk_level == "HIGH RISK" and fit_level == "HIGH FIT":
            synthesis_headline = "Contradictory Signals: Strong Candidate Match, but Severe Security Mismatch!"
            synthesis_body = f"Your candidate profile is an excellent match ({cand_match_score}% fit), but the opportunity contains critical security red flags ({safety_info.get('job_safety_score', 0)}/100 safety score). Safety guardrail requires manual employer verification before applying."
        elif risk_level == "HIGH RISK":
            synthesis_headline = "Severe Safety Concerns Identified"
            synthesis_body = f"The job opportunity presents high security risk ({safety_info.get('job_safety_score', 0)}/100 safety score). Application is strongly discouraged until credentials are independently verified."
        elif fit_level == "HIGH FIT":
            synthesis_headline = "Strong Opportunity Alignment"
            synthesis_body = f"The listing appears safe ({safety_info.get('job_safety_score', 0)}/100 safety score) and your qualification match is strong ({cand_match_score}% fit)."
        else:
            synthesis_headline = "Low Qualification Alignment"
            synthesis_body = f"The listing appears safe, but significant qualification or experience gaps were detected ({cand_match_score}% fit)."

        return {
            "synthesis_headline": synthesis_headline,
            "synthesis_body": synthesis_body,
            "evidence_count": len(sorted_evidence),
            "top_reasons": sorted_evidence[:4],
            "all_evidence": sorted_evidence
        }
