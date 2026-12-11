"""
services/matching_service.py
============================
Stage 7 Decision Engine & Job ↔ Candidate Matching Service.
Refactored for Phase 1-8 to integrate ApplicationDecisionEngine, RiskFitMatrixService, ExplanationEngineService, ActionEngineService, RiskMemoryService, HistoricalSalaryService, and JobPassportService.
"""

from typing import Dict, List, Any, Optional
from .job_schema import NormalizedJob, JobAnalysisReport
from .candidate_schema import CandidateProfile, normalize_skill
from .decision_engine import ApplicationDecisionEngine
from .matrix_service import RiskFitMatrixService
from .explanation_engine import ExplanationEngineService
from .action_engine import ActionEngineService
from .risk_memory_service import RiskMemoryService
from .historical_salary_service import HistoricalSalaryService
from .passport_service import JobPassportService

class JobMatchingService:
    """Matches Candidate Profiles against Job Intelligence Reports and evaluates Application Decisions."""

    def __init__(self):
        self.decision_engine = ApplicationDecisionEngine()
        self.matrix_service = RiskFitMatrixService()
        self.explanation_engine = ExplanationEngineService()
        self.action_engine = ActionEngineService()
        self.risk_memory = RiskMemoryService()
        self.historical_salary = HistoricalSalaryService()
        self.passport_service = JobPassportService(
            risk_memory=self.risk_memory,
            historical_salary=self.historical_salary
        )

    def match_candidate_to_job(
        self, candidate_data: Dict[str, Any],
        job_report: JobAnalysisReport,
        job_fields_status: Optional[Dict[str, str]] = None,
        resume_extraction_status: Optional[Dict[str, str]] = None,
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        # 1. Reconstruct Candidate Profile Dataclass if dict provided
        if isinstance(candidate_data, dict):
            cand_skills = [normalize_skill(s) for s in candidate_data.get('skills', [])]
            cand_years = float(candidate_data.get('years_of_experience', 0.0))
            cand_exp_level = candidate_data.get('experience_level', 'Entry Level')
            cand_edu = candidate_data.get('education', [])
        else:
            cand_skills = candidate_data.skills
            cand_years = candidate_data.years_of_experience
            cand_exp_level = candidate_data.experience_level
            cand_edu = candidate_data.education

        job_info = job_report.job_info

        # 2. Skill Matching Logic (Using Stage 6 Skill Normalization)
        job_skills_raw = job_info.get('skills', '').split(',')
        job_skills_norm = set([normalize_skill(s) for s in job_skills_raw if s.strip() and s.strip() != 'Not specified'])
        cand_skills_set = set(cand_skills)

        matched_skills = sorted(list(cand_skills_set.intersection(job_skills_norm)))
        missing_skills = sorted(list(job_skills_norm.difference(cand_skills_set)))

        if job_skills_norm:
            skill_match_score = int(round((len(matched_skills) / len(job_skills_norm)) * 100))
        else:
            skill_match_score = 85

        # 3. Experience Fit Logic
        job_exp_req = job_info.get('experience', 'Entry Level')
        exp_score = self._calculate_experience_fit(cand_years, cand_exp_level, job_exp_req)

        # 4. Education Fit Logic
        edu_score, edu_status = self._calculate_education_fit(cand_edu, job_info.get('degree', "Bachelor's"))

        # 5. Overall Candidate Match Score (Weighted Combination)
        candidate_match_score = int(round(
            (skill_match_score * 0.50) + (exp_score * 0.35) + (edu_score * 0.15)
        ))

        match_result_meta = {
            "candidate_match_score": candidate_match_score,
            "skill_match_score": skill_match_score,
            "matched_skills": matched_skills,
            "missing_skills": missing_skills,
            "experience_fit_score": exp_score,
            "education_fit_score": edu_score,
            "education_status": edu_status
        }

        # 6. Phase 1 "Should I Apply?" Central Decision Engine Evaluation
        decision = self.decision_engine.evaluate_decision(
            job_report=job_report,
            match_result=match_result_meta,
            candidate_profile=candidate_data if isinstance(candidate_data, dict) else candidate_data.to_dict(),
            job_fields_status=job_fields_status,
            resume_extraction_status=resume_extraction_status
        )

        # 7. Phase 2 Risk × Fit Matrix Calculation
        matrix_data = self.matrix_service.compute_matrix_position(
            job_report=job_report,
            match_result=match_result_meta,
            decision_report=decision,
            job_fields_status=job_fields_status,
            resume_extraction_status=resume_extraction_status
        )

        # 8. Phase 3 Evidence-Based Explanations Engine Evaluation
        explanation_data = self.explanation_engine.generate_explanations(
            job_report=job_report,
            match_result=match_result_meta,
            decision_report=decision,
            matrix_data=matrix_data,
            candidate_profile=candidate_data if isinstance(candidate_data, dict) else candidate_data.to_dict(),
            job_fields_status=job_fields_status,
            resume_extraction_status=resume_extraction_status
        )

        # 9. Phase 5 "What Would Change Our Decision?" Action Engine Evaluation
        action_data = self.action_engine.generate_actions(
            verdict=decision['verdict'],
            quadrant=matrix_data['quadrant'],
            evidence_items=explanation_data['all_evidence'],
            salary_info=job_report.salary_analysis,
            match_result=match_result_meta,
            safety_info=job_report.safety_analysis
        )

        # 10. Phase 4, Phase 7 & Phase 8 Job Passport & Intelligence Aggregation
        job_passport = self.passport_service.build_passport(
            job_report=job_report,
            match_result=match_result_meta,
            decision_report=decision,
            matrix_data=matrix_data,
            explanation_data=explanation_data,
            action_data=action_data,
            job_fields_status=job_fields_status,
            resume_extraction_status=resume_extraction_status,
            user_id=user_id
        )

        match_result_meta["application_decision"] = decision
        match_result_meta["risk_fit_matrix"] = matrix_data
        match_result_meta["evidence_explanations"] = explanation_data
        match_result_meta["actionable_decisions"] = action_data
        match_result_meta["job_passport"] = job_passport
        return match_result_meta

    def _calculate_experience_fit(self, cand_years: float, cand_level: str, job_req: str) -> int:
        exp_map = {'Entry Level': 0.5, 'Mid Level': 3.0, 'Senior': 6.0, 'Executive': 10.0}
        req_years = exp_map.get(job_req, 1.0)

        if cand_years >= req_years:
            return 100
        elif cand_years >= req_years * 0.7:
            return 85
        elif cand_years >= req_years * 0.4:
            return 60
        else:
            return 40

    def _calculate_education_fit(self, cand_edu: List[Any], job_req_degree: str) -> Tuple[int, str]:
        if not cand_edu:
            return 80, "Unknown / Not Disclosed on Resume"

        degree_rank = {"High School": 1, "Diploma": 2, "Bachelor's": 3, "Master's": 4, "PhD": 5}
        job_rank = degree_rank.get(job_req_degree, 3)

        cand_max_rank = 3
        for edu in cand_edu:
            deg = edu.get('degree', "Bachelor's") if isinstance(edu, dict) else str(edu)
            rank = degree_rank.get(deg, 3)
            if rank > cand_max_rank:
                cand_max_rank = rank

        if cand_max_rank >= job_rank:
            return 100, "Requirements Satisfied"
        else:
            return 70, "Below Required Degree Level"

    def compare_multiple_jobs(self, candidate_data: Dict[str, Any], job_reports: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Compares multiple analyzed jobs for the current candidate and maps each onto the matrix."""
        comparisons = []
        best_job = None
        best_app_score = -1

        for idx, job_entry in enumerate(job_reports, 1):
            job_title = job_entry.get('title', f"Job #{idx}")
            job_report = job_entry['report'] if 'report' in job_entry else job_entry

            match_res = self.match_candidate_to_job(candidate_data, job_report)
            app_dec = match_res['application_decision']
            matrix_data = match_res['risk_fit_matrix']
            expl_data = match_res['evidence_explanations']

            comp_item = {
                "job_title": job_title,
                "application_score": app_dec['application_score'],
                "verdict": app_dec['verdict'],
                "candidate_match_score": match_res['candidate_match_score'],
                "skill_match_score": match_res['skill_match_score'],
                "job_safety_score": job_report.safety_analysis.get('job_safety_score', 100),
                "trust_score": job_report.trust_analysis.get('trust_score', 100),
                "predicted_salary": job_report.salary_analysis.get('predicted_salary', 'N/A'),
                "reasons_why": app_dec.get('reasons_why', []),
                "matrix_coordinates": matrix_data['css_coordinates'],
                "matrix_quadrant": matrix_data['quadrant'],
                "matrix_label": matrix_data['quadrant_label'],
                "synthesis_headline": expl_data['synthesis_headline'],
                "job_passport": match_res['job_passport']
            }
            comparisons.append(comp_item)

            if app_dec['application_score'] > best_app_score:
                best_app_score = app_dec['application_score']
                best_job = comp_item

        return {
            "comparisons": comparisons,
            "recommended_best_opportunity": best_job
        }
