"""
services/trust_service.py
==========================
Company Trust & Credibility Scoring Service for Stage 4.
Evaluates company domain, website, logo, and verification status.
Strictly distinguishes verified corporate domains, public webmail,
known suspicious domains, and unknown unverified domains.
"""

from typing import Dict, List, Any
from .job_schema import NormalizedJob, FREE_EMAILS, KNOWN_SUSPICIOUS_DOMAINS, classify_email_domain

class CompanyTrustService:
    def calculate_trust_score(self, job: NormalizedJob, rule_evaluation: Dict[str, Any] = None) -> Dict[str, Any]:
        trust = 100
        verification_status = "VERIFIED"
        positive_signals = []
        negative_signals = []

        # Website Check
        if job.has_website == 1:
            positive_signals.append("Official company website available.")
        else:
            trust -= 30
            negative_signals.append("Missing company website.")

        # Logo Check
        if job.has_logo == 1:
            positive_signals.append("Official company logo present.")
        else:
            trust -= 15
            negative_signals.append("Missing company logo.")

        # Domain Check using Category Classification
        dom_cat = classify_email_domain(job.email_domain)
        if dom_cat == 'KNOWN_SUSPICIOUS':
            trust -= 30
            negative_signals.append(f"Known suspicious recruitment domain used ({job.email_domain}).")
        elif dom_cat == 'FREE_PROVIDER':
            trust -= 30
            negative_signals.append(f"Public email domain used ({job.email_domain}).")
        elif dom_cat == 'UNKNOWN_UNVERIFIED':
            trust -= 15
            negative_signals.append(f"Unverified email domain used ({job.email_domain}).")
        elif dom_cat == 'MISSING':
            trust -= 20
            negative_signals.append("No contact email domain provided.")
        elif dom_cat == 'VERIFIED_CORPORATE':
            positive_signals.append(f"Official corporate email domain ({job.email_domain}).")

        # Fee Check
        if job.application_fee == 1:
            trust -= 25
            negative_signals.append("Demands upfront application fee.")

        # Determine Verification Status
        if job.has_website == 0 and dom_cat in ['FREE_PROVIDER', 'KNOWN_SUSPICIOUS', 'MISSING']:
            verification_status = "UNABLE TO VERIFY"
        elif trust < 50 or dom_cat == 'KNOWN_SUSPICIOUS':
            verification_status = "LOW CREDIBILITY"
        elif dom_cat == 'UNKNOWN_UNVERIFIED':
            verification_status = "UNVERIFIED"
        else:
            verification_status = "VERIFIED"

        trust_score = max(0, min(100, trust))

        return {
            "trust_score": trust_score,
            "verification_status": verification_status,
            "positive_signals": positive_signals,
            "negative_signals": negative_signals,
            "explainable_summary": f"Company Credibility Status: '{verification_status}' with a Trust Score of {trust_score}/100."
        }
