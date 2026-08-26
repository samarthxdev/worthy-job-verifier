"""
services/rule_engine.py
========================
Deterministic Security & Risk Signal Engine for Stage 4.
Evaluates deterministic security flags, severity metrics, and safety recommendations.
"""

from typing import Dict, List, Any
from .job_schema import NormalizedJob, FREE_EMAILS

class RuleEngineService:
    def evaluate_rules(self, job: NormalizedJob, salary_analysis: Dict[str, Any] = None) -> Dict[str, Any]:
        risk_flags = []
        positive_signals = []
        rule_deductions = 0

        # --- DETERMINISTIC RED FLAGS ---

        # 1. Application Fee (CRITICAL)
        if job.application_fee == 1:
            rule_deductions += 35
            risk_flags.append({
                "code": "APPLICATION_FEE",
                "severity": "CRITICAL",
                "message": "Application / Processing Fee requested (High-risk scam indicator)."
            })

        # 2. Unverified Public Email Domain (HIGH)
        if job.email_domain in FREE_EMAILS:
            rule_deductions += 25
            risk_flags.append({
                "code": "PUBLIC_EMAIL_DOMAIN",
                "severity": "HIGH",
                "message": f"Recruiter contact email uses a public domain ({job.email_domain}) rather than an official corporate domain."
            })

        # 3. Missing Company Website (HIGH)
        if job.has_website == 0:
            rule_deductions += 20
            risk_flags.append({
                "code": "MISSING_WEBSITE",
                "severity": "HIGH",
                "message": "No official company website or digital footprint provided."
            })

        # 4. Missing Company Logo (MEDIUM)
        if job.has_logo == 0:
            rule_deductions += 10
            risk_flags.append({
                "code": "MISSING_LOGO",
                "severity": "MEDIUM",
                "message": "Official company logo is absent from listing."
            })

        # 5. Urgent Hiring Tactics (LOW)
        if job.urgent_hiring == 1:
            rule_deductions += 10
            risk_flags.append({
                "code": "URGENT_HIRING",
                "severity": "LOW",
                "message": "Listing employs high-pressure 'Urgent Hiring' or immediate joining language."
            })

        # 6. Salary Anomaly Integration (HIGH)
        if salary_analysis and salary_analysis.get("is_anomaly"):
            rule_deductions += 20
            risk_flags.append({
                "code": "SALARY_ANOMALY",
                "severity": "HIGH",
                "message": salary_analysis.get("anomaly_reason", "Advertised salary significantly deviates from market estimation.")
            })

        # --- POSITIVE / LOW-RISK SIGNALS ---
        if job.has_website == 1:
            positive_signals.append("Official company website available for verification.")
        if job.has_logo == 1:
            positive_signals.append("Verified company logo present on listing.")
        if job.email_domain not in FREE_EMAILS:
            positive_signals.append(f"Official corporate email domain confirmed ({job.email_domain}).")
        if job.application_fee == 0:
            positive_signals.append("No application fee required (Standard recruitment practice).")
        if job.urgent_hiring == 0:
            positive_signals.append("Normal recruitment timeline observed.")

        # Determine Rule Risk Category
        if rule_deductions >= 50 or any(f["severity"] == "CRITICAL" for f in risk_flags):
            rule_risk_level = "HIGH RISK"
        elif rule_deductions >= 25:
            rule_risk_level = "MEDIUM RISK"
        else:
            rule_risk_level = "LOW RISK"

        return {
            "rule_risk_level": rule_risk_level,
            "rule_deductions": rule_deductions,
            "risk_flags": risk_flags,
            "positive_signals": positive_signals,
            "has_critical_flag": any(f["severity"] == "CRITICAL" for f in risk_flags)
        }
