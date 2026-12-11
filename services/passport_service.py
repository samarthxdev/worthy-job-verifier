"""
services/passport_service.py
============================
Phase 4 Job Passport, Phase 5 Actions, Phase 6 Outcomes, Phase 7 Risk Memory, Phase 8 Salary Intelligence & Phase 9 External Verification Integration.
Consumes 100% existing outputs from Stages 4-7, Phase 1-8, and connects with ExternalVerificationService.
Produces standardized, single-source-of-truth "Job Passport" artifact structure.
"""

import time
from typing import Dict, List, Any, Optional
from .job_schema import JobAnalysisReport
from .feedback_store import JobFeedbackStore
from .risk_memory_service import RiskMemoryService
from .historical_salary_service import HistoricalSalaryService
from .external_verification_service import ExternalVerificationService

class JobPassportService:
    """Aggregates and formats standardized Job Passport artifacts from existing service outputs."""

    def __init__(
        self,
        feedback_store: Optional[JobFeedbackStore] = None,
        risk_memory: Optional[RiskMemoryService] = None,
        historical_salary: Optional[HistoricalSalaryService] = None,
        external_verifier: Optional[ExternalVerificationService] = None
    ):
        self.feedback_store = feedback_store or JobFeedbackStore()
        self.risk_memory = risk_memory or RiskMemoryService(feedback_store=self.feedback_store)
        self.historical_salary = historical_salary or HistoricalSalaryService(feedback_store=self.feedback_store)
        self.external_verifier = external_verifier or ExternalVerificationService()

    def build_passport(
        self,
        job_report: JobAnalysisReport,
        match_result: Dict[str, Any],
        decision_report: Dict[str, Any],
        matrix_data: Dict[str, Any],
        explanation_data: Dict[str, Any],
        action_data: Optional[Dict[str, Any]] = None,
        job_fields_status: Optional[Dict[str, str]] = None,
        resume_extraction_status: Optional[Dict[str, str]] = None,
        custom_passport_id: Optional[str] = None,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:

        job_info = job_report.job_info
        safety_info = job_report.safety_analysis
        trust_info = job_report.trust_analysis
        salary_info = job_report.salary_analysis

        passport_id = custom_passport_id or f"PASSPORT-{int(time.time())}"

        # 1. Job Identity Section
        job_identity = {
            "job_title": job_info.get('job_title') or "Software Engineer",
            "company_name": job_info.get('company_name') or "Tech Company",
            "location": job_info.get('location') or "Remote / Not provided",
            "employment_type": job_info.get('job_type') or "Full-Time",
            "work_setup": "Remote" if str(job_info.get('remote')) in ['1', 'Remote', 'Yes'] else "Onsite / In-Office",
            "experience_required": job_info.get('experience') or "Not provided",
            "education_required": job_info.get('degree') or "Bachelor's",
            "industry": job_info.get('industry') or "Information Technology"
        }

        # 2. Trust / Safety Section (Stage 4)
        trust_section = {
            "trust_score": trust_info.get('trust_score', 100),
            "safety_score": safety_info.get('job_safety_score', 100),
            "risk_level": safety_info.get('risk_level', 'LOW RISK'),
            "positive_signals": safety_info.get('positive_signals', []),
            "red_flags": safety_info.get('red_flags', [])
        }

        # 3. Phase 8 Historical Salary Intelligence Evaluation
        predicted_lpa = (
            round(float(salary_info['raw_salary']) / 100000.0, 1)
            if salary_info.get('raw_salary') is not None
            else salary_info.get('predicted_salary_val', 10.2)
        )
        salary_intel = self.historical_salary.analyze_historical_salary(
            job_info=job_info,
            model_predicted_lpa=predicted_lpa,
            model_range_str=salary_info.get('expected_range_lpa', 'Rs. 8.2 - 12.2 LPA'),
            advertised_lpa_str=salary_info.get('advertised_salary_lpa')
        )

        salary_disclosed = salary_info.get('salary_disclosed', False)
        salary_section = {
            "salary_disclosed": salary_disclosed,
            "advertised_salary": salary_intel.get('advertised_salary') if salary_disclosed else "Not provided",
            "estimated_salary": salary_intel.get('model_predicted_salary'),
            "expected_range": salary_intel.get('model_expected_range'),
            "position": salary_intel.get('position'),
            "position_label": salary_intel.get('position_label'),
            "interpretation": salary_intel.get('interpretation'),
            "sample_size": salary_intel.get('sample_size'),
            "sample_confidence": salary_intel.get('sample_confidence'),
            "historical_range": salary_intel.get('historical_range'),
            "is_anomaly": salary_intel.get('is_anomaly')
        }

        # 4. Phase 9 External Verification Evaluation
        external_verification = self.external_verifier.verify_company_and_job(
            job_info=job_info,
            advertised_salary_text=salary_section.get('advertised_salary')
        )

        # 5. Candidate Fit Section (Stage 7)
        is_fit_missing = matrix_data.get('data_completeness', {}).get('is_fit_missing', False)
        candidate_fit_section = {
            "fit_available": not is_fit_missing,
            "candidate_match_score": match_result.get('candidate_match_score') if not is_fit_missing else "Unavailable",
            "skill_match_score": match_result.get('skill_match_score', 0),
            "experience_fit_score": match_result.get('experience_fit_score', 0),
            "education_fit_score": match_result.get('education_fit_score', 0),
            "matched_skills": match_result.get('matched_skills', []),
            "missing_skills": match_result.get('missing_skills', [])
        }

        # 6. Risk × Fit Section (Phase 2)
        risk_fit_section = {
            "quadrant": matrix_data.get('quadrant', 'APPLY'),
            "quadrant_label": matrix_data.get('quadrant_label', 'APPLY'),
            "risk_level": matrix_data.get('risk_level', 'LOW RISK'),
            "fit_level": matrix_data.get('fit_level', 'HIGH FIT'),
            "coordinates": matrix_data.get('css_coordinates', {}),
            "explanation": matrix_data.get('detail_panel', {}).get('matrix_explanation', '')
        }

        # 7. Should I Apply Decision Section (Phase 1)
        decision_section = {
            "verdict": decision_report.get('verdict', '🟢 WORTH APPLYING'),
            "application_score": decision_report.get('application_score', 0),
            "analysis_confidence": decision_report.get('analysis_confidence', 'High'),
            "dimensions": decision_report.get('dimensions', {})
        }

        # 8. Evidence & Why We Think This (Phase 3)
        evidence_section = {
            "synthesis_headline": explanation_data.get('synthesis_headline', ''),
            "synthesis_body": explanation_data.get('synthesis_body', ''),
            "top_reasons": explanation_data.get('top_reasons', []),
            "all_evidence": explanation_data.get('all_evidence', [])
        }

        # 9. What Would Change Our Decision? Actions Section (Phase 5)
        actions_section = action_data or {
            "summary_statement": "No significant blockers detected.",
            "action_count": 0,
            "actions": []
        }

        # 10. Phase 7 Job & Recruiter Risk Memory Analysis
        memory_analysis = self.risk_memory.analyze_risk_memory(
            job_info=job_info,
            safety_info=safety_info
        )

        # 11. Key Warnings Section
        warnings = [
            item for item in explanation_data.get('all_evidence', [])
            if item.get('severity') in ['CRITICAL', 'WARNING']
        ]

        # 12. Persist Prediction Snapshot for Phase 6 Feedback & Phase 7 Memory System
        self.feedback_store.save_prediction_snapshot(
            passport_id=passport_id,
            job_identity=job_identity,
            decision_report=decision_report,
            matrix_data=matrix_data,
            safety_info=safety_info,
            salary_info=salary_info,
            match_result=match_result,
            user_id=user_id
        )

        # 13. Retrieve outcome timeline (if already reported)
        record = self.feedback_store.get_record(passport_id)
        outcome_data = record.get('outcome', {}) if record else {}

        # 14. Passport Metadata & Timestamps
        passport_metadata = {
            "passport_id": passport_id,
            "analyzed_date": time.strftime("%d %b %Y"),
            "status": "VALIDATED"
        }

        return {
            "metadata": passport_metadata,
            "job_identity": job_identity,
            "trust": trust_section,
            "salary": salary_section,
            "external_verification": external_verification,
            "candidate_fit": candidate_fit_section,
            "risk_fit": risk_fit_section,
            "decision": decision_section,
            "evidence": evidence_section,
            "what_would_change_our_decision": actions_section,
            "risk_memory": memory_analysis,
            "warnings": warnings if warnings else [{"title": "No Major Warnings", "description": "No critical security or credibility red flags detected.", "severity": "POSITIVE"}],
            "real_world_outcome": outcome_data
        }
