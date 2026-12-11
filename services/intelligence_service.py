"""
services/intelligence_service.py
==================================
Unified Job Intelligence & Safety Engine Orchestrator for Stage 4.
Synthesizes Random Forest ML, Rule Engine, Salary Anomaly, and Company Trust.
"""

from typing import Dict, Any
from .job_schema import NormalizedJob, JobAnalysisReport
from .extractor import JobDescriptionParser
from .salary_service import SalaryPredictionService
from .fraud_service import FraudDetectionService
from .rule_engine import RuleEngineService
from .trust_service import CompanyTrustService
from .adaptive_learning_service import AdaptiveLearningService

class JobIntelligenceService:
    def __init__(self):
        self.parser = JobDescriptionParser()
        self.salary_service = SalaryPredictionService()
        self.fraud_service = FraudDetectionService()
        self.rule_engine = RuleEngineService()
        self.trust_service = CompanyTrustService()
        self.adaptive_learning = AdaptiveLearningService()

    def parse_job_text(self, text: str) -> Dict[str, Any]:
        """Parses raw text and returns extracted fields with confidence statuses."""
        return self.parser.parse(text)

    def analyze_job(self, input_data: Dict[str, Any], fields_status: Dict[str, str] = None) -> JobAnalysisReport:
        """Main service entry point for Stage 4 Unified Safety Analysis."""
        # 1. Normalize job inputs
        if fields_status and 'fields_status' not in input_data:
            payload = dict(input_data)
            payload['fields_status'] = fields_status
        else:
            payload = input_data
        job = NormalizedJob.from_dict(payload)

        # 2. Run Salary Prediction & Adaptive Salary Calibration
        salary_res = self.salary_service.predict_salary(job)
        base_inr = float(salary_res.get("raw_predicted_inr") or 0.0)
        if base_inr > 0:
            sal_cal = self.adaptive_learning.calibrate_salary(job, base_inr)
            if sal_cal["sample_count"] > 0 and abs(sal_cal["delta_lpa"]) >= 0.2:
                adj_inr = sal_cal["calibrated_inr"]
                adj_low = adj_inr * 0.80
                adj_high = adj_inr * 1.20
                salary_res["predicted_salary_lpa"] = self.salary_service._format_lpa(adj_inr)
                salary_res["expected_range_lpa"] = f"{self.salary_service._format_lpa(adj_low)} - {self.salary_service._format_lpa(adj_high)}"
                salary_res["monthly_estimated"] = f"Rs. {int((adj_inr / 12) // 1000)}k/mo"
                salary_res["adaptive_calibration"] = sal_cal

        # 3. Run Fraud ML Classifier (Random Forest)
        fraud_res = self.fraud_service.detect_fraud(job)

        # 4. Evaluate Security Rules & Risk Flags
        rule_res = self.rule_engine.evaluate_rules(job, salary_res)

        # 5. Evaluate Company Trust & Verification
        trust_res = self.trust_service.calculate_trust_score(job, rule_res)

        # 6. Synthesize Unified Job Safety Score + Adaptive User-Behavior Calibration
        base_ml_prob = fraud_res.get("fraud_probability", 0.0)
        fraud_cal = self.adaptive_learning.calibrate_fraud(job, base_ml_prob)
        ml_prob = fraud_cal["calibrated_prob"]
        rule_deductions = rule_res.get("rule_deductions", 0)

        # Unified Risk Score (0 = Completely Safe, 100 = Highest Risk)
        aggregated_risk_score = min(100, int(round((ml_prob * 0.5) + (rule_deductions * 0.5))))
        job_safety_score = 100 - aggregated_risk_score

        # Determine Final Safety Category & Non-Absolute Recommendation
        if aggregated_risk_score >= 60 or rule_res.get("has_critical_flag"):
            risk_level = "HIGH RISK"
            recommendation = "Proceed with extreme caution. High-risk fraud signals or payment demands detected."
        elif aggregated_risk_score >= 30:
            risk_level = "MEDIUM RISK"
            recommendation = "Proceed with caution. Several suspicious signals require company verification."
        else:
            risk_level = "LOW RISK"
            recommendation = "Job listing shows high safety signals and standard hiring indicators."

        # Compile red flags list
        red_flags = [flag["message"] for flag in rule_res.get("risk_flags", [])]
        pos_signals = list(rule_res.get("positive_signals", []))
        for ev in fraud_cal.get("evidence", []):
            if "flagged" in ev.lower():
                red_flags.append(ev)
            else:
                pos_signals.append(ev)

        safety_analysis = {
            "job_safety_score": job_safety_score,
            "risk_score": aggregated_risk_score,
            "risk_level": risk_level,
            "is_fake": fraud_res.get("is_fake", False),
            "prediction_label": fraud_res.get("prediction_label", "GENUINE JOB POSTING"),
            "ml_confidence": fraud_res.get("confidence", 100.0),
            "fraud_probability": ml_prob,
            "red_flags": red_flags,
            "positive_signals": pos_signals,
            "recommendation": recommendation,
            "adaptive_learning": {
                "samples_applied": fraud_cal.get("sample_count", 0),
                "probability_delta": fraud_cal.get("delta", 0.0),
            },
        }

        # 8. Job Information Summary
        job_info = {
            "job_title": job.job_title,
            "company_name": job.company_name,
            "company_size": job.company_size,
            "experience": job.experience,
            "degree": job.degree,
            "job_type": job.job_type,
            "industry": job.industry,
            "remote": "Yes" if job.remote == 1 else "No",
            "has_website": "Yes" if job.has_website == 1 else "No",
            "has_logo": "Yes" if job.has_logo == 1 else "No",
            "email_domain": job.email_domain,
            "application_fee": "Yes" if job.application_fee == 1 else "No",
            "urgent_hiring": "Yes" if job.urgent_hiring == 1 else "No",
            "skills": job.skills
        }

        return JobAnalysisReport(
            success=True,
            job_info=job_info,
            salary_analysis=salary_res,
            safety_analysis=safety_analysis,
            trust_analysis=trust_res,
            rule_analysis=rule_res
        )

    def analyze_job_text(self, text: str) -> Dict[str, Any]:
        """Convenience method: Extracts fields from raw text and runs full analysis."""
        parsed = self.parse_job_text(text)
        extracted = parsed['extracted_fields']
        statuses = parsed['fields_status']

        report = self.analyze_job(extracted, fields_status=statuses)

        return {
            "success": True,
            "extracted_fields": extracted,
            "fields_status": statuses,
            "report": report
        }

    def analyze_job_from_text(self, text: str) -> JobAnalysisReport:
        """
        Phase 8 Bug Fix Compatibility Wrapper:
        Delegates to self.analyze_job(self.parse_job_text(text)['extracted_fields']) to return a JobAnalysisReport.
        """
        parsed = self.parse_job_text(text)
        return self.analyze_job(parsed['extracted_fields'])
