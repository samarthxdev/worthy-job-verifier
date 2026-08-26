"""
services/risk_memory_service.py
================================
Phase 7 Job & Recruiter Risk Memory Service for JobGuard.
Maintains cross-analysis memory of domain, company, recruiter email, and job description fingerprints.

Principles:
1. Remembers PATTERNS, never makes unsupported scam accusations.
2. Normalizes company domains and names carefully (stripping www., careers., pvt ltd, etc.).
3. Differentiates SYSTEM_DETECTED, USER_REPORTED, and VERIFIED sources.
4. Enforces false-positive protection (generic phrases do NOT trigger memory alerts).
5. Provides Low, Moderate, Strong similarity confidence tiers.
6. Operates gracefully with zero historical data.
"""

import re
import hashlib
from typing import Dict, List, Any, Optional
from .feedback_store import JobFeedbackStore

class RiskMemoryService:
    """Historical pattern indexing, matching, and risk memory service."""

    def __init__(self, feedback_store: Optional[JobFeedbackStore] = None):
        self.feedback_store = feedback_store or JobFeedbackStore()

    def normalize_domain(self, domain: Optional[str]) -> str:
        """Normalizes email or web domain (e.g. www.careers.company.com -> company.com)."""
        if not domain or domain in ['Not provided', 'None', '']:
            return ""
        d = str(domain).lower().strip()
        d = re.sub(r'^(https?://)?(www\.)?', '', d)
        d = re.sub(r'^careers?\.', '', d)
        d = d.split('/')[0]
        return d

    def normalize_company_name(self, name: Optional[str]) -> str:
        """Normalizes company name removing legal suffixes and punctuation."""
        if not name or name in ['Not provided', 'None', '']:
            return ""
        n = str(name).lower().strip()
        n = re.sub(r'\b(pvt|ltd|inc|corp|corporation|llc|private|limited|co)\b', '', n)
        n = re.sub(r'[^\w\s]', '', n)
        return ' '.join(n.split())

    def compute_text_fingerprint(self, text: Optional[str]) -> str:
        """Computes a normalized SHA-256 fingerprint for job description texts."""
        if not text or len(str(text).strip()) < 30:
            return ""
        # Clean text ignoring whitespace and case
        cleaned = re.sub(r'\s+', '', str(text).lower())
        return hashlib.sha256(cleaned.encode('utf-8')).hexdigest()[:16]

    def analyze_risk_memory(
        self,
        job_info: Dict[str, Any],
        safety_info: Dict[str, Any],
        raw_job_text: Optional[str] = None
    ) -> Dict[str, Any]:
        """Compares current job listing identifiers against historical memory database."""
        db = self.feedback_store._load_db()

        curr_domain = self.normalize_domain(job_info.get('email_domain'))
        curr_company = self.normalize_company_name(job_info.get('company_name'))
        curr_fingerprint = self.compute_text_fingerprint(raw_job_text or job_info.get('description', ''))
        
        raw_fee = job_info.get('application_fee', 0)
        curr_fee = str(raw_fee) in ['1', 'Yes', 'True', 'true']

        # Skip public domains for recruiter domain tracking
        public_domains = {'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com', 'other_public.com'}
        trackable_domain = curr_domain if curr_domain and curr_domain not in public_domains else ""

        domain_matches = []
        company_matches = []
        fingerprint_matches = []

        system_fee_signals = 0
        user_reported_scams = 0
        user_reported_legit = 0

        for passport_id, record in db.items():
            snap = record.get('prediction_snapshot', {})
            identity = record.get('job_identity', {})
            outcome = record.get('outcome', {})

            hist_domain = self.normalize_domain(identity.get('email_domain') or snap.get('email_domain'))
            hist_company = self.normalize_company_name(identity.get('company_name'))
            hist_fingerprint = record.get('fingerprint', '')

            is_domain_match = bool(trackable_domain and hist_domain == trackable_domain)
            is_company_match = bool(curr_company and len(curr_company) > 3 and hist_company == curr_company)
            is_fingerprint_match = bool(curr_fingerprint and hist_fingerprint == curr_fingerprint)

            if is_domain_match:
                domain_matches.append(passport_id)
            if is_company_match:
                company_matches.append(passport_id)
            if is_fingerprint_match:
                fingerprint_matches.append(passport_id)

            if is_domain_match or is_company_match or is_fingerprint_match:
                # Check for risk signals in historical prediction snapshot
                risk_lvl = snap.get('risk_level', '')
                saf_score = snap.get('safety_score', 100)
                is_high_risk = risk_lvl == 'HIGH RISK' or saf_score < 70
                
                if is_high_risk or curr_fee:
                    system_fee_signals += 1

                if 'SUSPICIOUS' in str(outcome.get('safety_reported', '')) or 'SCAM' in str(outcome.get('safety_reported', '')):
                    user_reported_scams += 1
                elif 'LEGITIMATE' in str(outcome.get('safety_reported', '')):
                    user_reported_legit += 1

        total_matching_records = len(set(domain_matches + company_matches + fingerprint_matches))

        # --- SIMILARITY LEVEL & THRESHOLD EVALUATION ---
        if total_matching_records == 0:
            match_level = "NO_MATCH"
            headline = "No Historical Risk Patterns Detected"
            description = "No previous listings with matching domain, company credentials, or text fingerprints exist in memory."
            confidence = "Low"
            has_warning = False

        elif system_fee_signals >= 1 or user_reported_scams >= 2:
            match_level = "STRONG_MATCH"
            headline = "Similar Recruitment Risk Pattern Detected"
            description = f"Matching recruitment contact/domain appeared in {total_matching_records} previously analyzed listings ({system_fee_signals} with risk signals, {user_reported_scams} user-reported suspicious)."
            confidence = "High"
            has_warning = True

        elif total_matching_records >= 2 or user_reported_scams == 1:
            match_level = "MODERATE_MATCH"
            headline = "Previous Historical Listings Identified"
            description = f"Matching employer credentials found in {total_matching_records} previous analyses."
            confidence = "Moderate"
            has_warning = True

        else: # Weak overlap (1 clean listing)
            match_level = "WEAK_MATCH"
            headline = "Known Employer Entity"
            description = f"Matching company credentials identified in 1 previously analyzed opportunity."
            confidence = "Low"
            has_warning = False

        return {
            "match_level": match_level,
            "headline": headline,
            "description": description,
            "confidence": confidence,
            "has_warning": has_warning,
            "pattern_summary": {
                "total_matched_records": total_matching_records,
                "domain_matches_count": len(domain_matches),
                "company_matches_count": len(company_matches),
                "fingerprint_matches_count": len(fingerprint_matches),
                "system_detected_risk_signals": system_fee_signals,
                "user_reported_suspicious_count": user_reported_scams,
                "user_reported_legitimate_count": user_reported_legit
            },
            "fingerprint": curr_fingerprint
        }
