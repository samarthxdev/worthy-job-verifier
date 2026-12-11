"""
services/adaptive_learning_service.py
====================================
Self-improving user-behavior calibration engine for Worthy.
Learns continuously from real-world user outcomes and feedback stored in SQLite
(`adaptive_weights` table) without overwriting static baseline `.pkl` artifacts.

Capabilities:
1. Fraud/Safety Bayesian Calibration:
   - Tracks confirmed scams vs. verified legitimate outcomes across domains,
     companies, and job-signal patterns (e.g., industry + job_type + fee + urgent).
   - Applies smoothed, bounded probability adjustments (+-22 pts max) so noisy
     single reports cannot hijack scores, while repeated real feedback calibrates accuracy.
2. Salary Market Calibration:
   - Learns empirical residual bias (actual_lpa - predicted_lpa) per industry and
     experience level with Bayesian shrinkage toward 0.
"""

import re
from typing import Any, Dict, List, Optional

from .db import get_db_connection, get_db_path
from .job_schema import NormalizedJob, classify_email_domain


PUBLIC_DOMAINS = {
    'gmail.com', 'yahoo.com', 'hotmail.com', 'outlook.com',
    'other_public.com', 'protonmail.com', 'icloud.com', ''
}


class AdaptiveLearningService:
    """Online user-behavior calibration service backed by SQLite `adaptive_weights`."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def _conn(self):
        return get_db_connection(self.db_path or get_db_path())

    @staticmethod
    def _norm_domain(domain: Optional[str]) -> str:
        if not domain or str(domain).strip() in {'Not provided', 'None', ''}:
            return ''
        d = str(domain).lower().strip()
        d = re.sub(r'^(https?://)?(www\.)?', '', d)
        d = re.sub(r'^careers?\.', '', d)
        return d.split('/')[0]

    @staticmethod
    def _norm_company(name: Optional[str]) -> str:
        if not name or str(name).strip() in {'Not provided', 'None', ''}:
            return ''
        n = str(name).lower().strip()
        n = re.sub(r'\b(pvt|ltd|inc|corp|corporation|llc|private|limited|co)\b', '', n)
        n = re.sub(r'[^\w\s]', '', n)
        return ' '.join(n.split())

    def _upsert_weight(
        self,
        key: str,
        category: str,
        pos_delta: float = 0.0,
        neg_delta: float = 0.0,
        val_delta: float = 0.0,
        samples_delta: int = 1,
    ) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                INSERT INTO adaptive_weights (key, category, pos_count, neg_count, sum_val, sample_count, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(key) DO UPDATE SET
                    pos_count = pos_count + excluded.pos_count,
                    neg_count = neg_count + excluded.neg_count,
                    sum_val = sum_val + excluded.sum_val,
                    sample_count = sample_count + excluded.sample_count,
                    updated_at = datetime('now')
                """,
                (key, category, float(pos_delta), float(neg_delta), float(val_delta), int(samples_delta)),
            )

    def _get_weights(self, keys: List[str]) -> Dict[str, Dict[str, Any]]:
        clean_keys = [k for k in keys if k]
        if not clean_keys:
            return {}
        placeholders = ','.join('?' for _ in clean_keys)
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT key, category, pos_count, neg_count, sum_val, sample_count FROM adaptive_weights WHERE key IN ({placeholders})",
                tuple(clean_keys),
            ).fetchall()
            return {r['key']: dict(r) for r in rows}

    def learn_from_passport(
        self,
        passport_record: Dict[str, Any],
        is_scam_label: Optional[bool] = None,
        actual_salary_lpa: Optional[float] = None,
        feedback_accurate: Optional[bool] = None,
    ) -> Dict[str, Any]:
        """Updates adaptive behavioral weights from a user's outcome or feedback."""
        if not passport_record:
            return {'updated': False}

        identity = passport_record.get('job_identity') or {}
        snap = passport_record.get('prediction_snapshot') or {}

        domain = self._norm_domain(identity.get('email_domain') or snap.get('email_domain'))
        company = self._norm_company(identity.get('company_name'))
        norm_job = NormalizedJob.from_dict(identity)
        industry = norm_job.industry
        experience = norm_job.experience
        job_type = norm_job.job_type
        dom_cat = classify_email_domain(domain)

        # Infer scam/legit label from outcome if not explicitly passed
        if is_scam_label is None:
            outcome = passport_record.get('outcome') or {}
            rec_status = str(outcome.get('recruitment_status') or '').upper()
            safety_rep = str(outcome.get('safety_reported') or '').upper()
            if safety_rep in {'SCAM_CONFIRMED', 'FEE_DEMANDED', 'PHISHING'} or rec_status in {'SCAM', 'FRAUD'}:
                is_scam_label = True
            elif safety_rep in {'LEGIT_CONFIRMED', 'VERIFIED_SAFE'} or rec_status in {'OFFER_RECEIVED', 'HIRED', 'INTERVIEWED', 'GENUINE'}:
                is_scam_label = False

        updated_keys: List[str] = []
        if is_scam_label is not None:
            pos_d = 1.0 if is_scam_label else 0.0  # pos_count = scam signals
            neg_d = 0.0 if is_scam_label else 1.0  # neg_count = legit signals

            if domain and domain not in PUBLIC_DOMAINS:
                k = f"domain:{domain}"
                self._upsert_weight(k, 'fraud_domain', pos_delta=pos_d, neg_delta=neg_d)
                updated_keys.append(k)

            if company and len(company) > 2:
                k = f"company:{company}"
                self._upsert_weight(k, 'fraud_company', pos_delta=pos_d, neg_delta=neg_d)
                updated_keys.append(k)

            pat_key = f"pattern:{industry}|{job_type}|{dom_cat}"
            self._upsert_weight(pat_key, 'fraud_pattern', pos_delta=pos_d, neg_delta=neg_d)
            updated_keys.append(pat_key)

        if feedback_accurate is not None:
            self._upsert_weight(
                'global:accuracy',
                'accuracy',
                pos_delta=1.0 if feedback_accurate else 0.0,
                neg_delta=0.0 if feedback_accurate else 1.0,
            )
            updated_keys.append('global:accuracy')

        if actual_salary_lpa is not None:
            try:
                actual_lpa = float(actual_salary_lpa)
                if 0.5 <= actual_lpa <= 250.0:
                    # Estimate predicted midpoint from snapshot range (e.g. "Rs. 8.0 LPA - Rs. 12.0 LPA")
                    pred_lpa = self._extract_midpoint_lpa(snap.get('expected_salary_range')) or actual_lpa
                    residual = actual_lpa - pred_lpa
                    sal_key = f"salary:{industry}|{experience}"
                    self._upsert_weight(sal_key, 'salary_bias', val_delta=residual, samples_delta=1)
                    updated_keys.append(sal_key)
            except (TypeError, ValueError):
                pass

        return {'updated': bool(updated_keys), 'keys': updated_keys}

    @staticmethod
    def _extract_midpoint_lpa(range_str: Optional[str]) -> Optional[float]:
        if not range_str:
            return None
        nums = re.findall(r'(\d+(?:\.\d+)?)', str(range_str))
        if len(nums) >= 2:
            return (float(nums[0]) + float(nums[1])) / 2.0
        if len(nums) == 1:
            return float(nums[0])
        return None

    def calibrate_fraud(self, job: NormalizedJob, base_fraud_prob: float) -> Dict[str, Any]:
        """Applies smoothed Bayesian calibration from learned user outcomes."""
        domain = self._norm_domain(job.email_domain)
        company = self._norm_company(job.company_name)
        dom_cat = classify_email_domain(domain)
        pat_key = f"pattern:{job.industry}|{job.job_type}|{dom_cat}"

        keys = [pat_key]
        if domain and domain not in PUBLIC_DOMAINS:
            keys.append(f"domain:{domain}")
        if company and len(company) > 2:
            keys.append(f"company:{company}")

        weights = self._get_weights(keys)
        if not weights:
            return {
                'calibrated_prob': round(float(base_fraud_prob), 2),
                'delta': 0.0,
                'sample_count': 0,
                'evidence': [],
            }

        total_delta = 0.0
        total_samples = 0
        evidence: List[str] = []

        for k, row in weights.items():
            pos = float(row['pos_count'])  # confirmed scams
            neg = float(row['neg_count'])  # confirmed legit
            n = int(row['sample_count'])
            if n <= 0:
                continue
            total_samples += n
            # Smoothed empirical scam rate vs neutral 0.5 prior (shrinkage k=3)
            smoothed_rate = (pos + 1.5) / (pos + neg + 3.0)
            shift = (smoothed_rate - 0.5) * 32.0  # max ~ +-16 per signal
            weight_mult = 1.0 if k.startswith(('domain:', 'company:')) else 0.45
            total_delta += shift * weight_mult

            if k.startswith('domain:') and pos > neg:
                evidence.append(f"Adaptive learning: {int(pos)} user report(s) flagged domain '{domain}'.")
            elif k.startswith('company:') and neg > pos:
                evidence.append(f"Adaptive learning: {int(neg)} verified positive outcome(s) for '{job.company_name}'.")
            elif k.startswith('company:') and pos > neg:
                evidence.append(f"Adaptive learning: {int(pos)} user report(s) flagged '{job.company_name}'.")

        bounded_delta = max(-22.0, min(22.0, total_delta))
        calibrated = max(0.0, min(100.0, float(base_fraud_prob) + bounded_delta))
        return {
            'calibrated_prob': round(calibrated, 2),
            'delta': round(bounded_delta, 2),
            'sample_count': total_samples,
            'evidence': evidence,
        }

    def calibrate_salary(self, job: NormalizedJob, base_predicted_inr: float) -> Dict[str, Any]:
        """Applies Bayesian-shrunk salary bias learned from user-reported offers."""
        sal_key = f"salary:{job.industry}|{job.experience}"
        weights = self._get_weights([sal_key])
        row = weights.get(sal_key)
        if not row or int(row['sample_count']) <= 0:
            return {
                'calibrated_inr': float(base_predicted_inr),
                'delta_lpa': 0.0,
                'sample_count': 0,
            }

        n = int(row['sample_count'])
        sum_residual_lpa = float(row['sum_val'])
        # Shrinkage prevents noisy outliers when sample_count is small
        shrunk_delta_lpa = sum_residual_lpa / (n + 4.0)
        shrunk_delta_lpa = max(-15.0, min(25.0, shrunk_delta_lpa))
        adjusted_inr = max(180000.0, float(base_predicted_inr) + shrunk_delta_lpa * 100000.0)
        return {
            'calibrated_inr': adjusted_inr,
            'delta_lpa': round(shrunk_delta_lpa, 2),
            'sample_count': n,
        }

    def get_learning_stats(self) -> Dict[str, Any]:
        with self._conn() as conn:
            rows = conn.execute("SELECT category, pos_count, neg_count, sample_count FROM adaptive_weights").fetchall()
            passport_total = conn.execute("SELECT COUNT(*) FROM job_passports").fetchone()[0]

        outcomes_learned = 0
        fraud_signals = 0
        salary_samples = 0
        acc_pos = 0.0
        acc_neg = 0.0
        for r in rows:
            cat = r['category']
            if cat in {'fraud_domain', 'fraud_company'}:
                fraud_signals += int(r['sample_count'])
                outcomes_learned += int(r['sample_count'])
            elif cat == 'salary_bias':
                salary_samples += int(r['sample_count'])
                outcomes_learned += int(r['sample_count'])
            elif cat == 'accuracy':
                acc_pos += float(r['pos_count'])
                acc_neg += float(r['neg_count'])

        acc_total = acc_pos + acc_neg
        accuracy_pct = round((acc_pos / acc_total) * 100.0, 1) if acc_total > 0 else None
        return {
            'total_passports': int(passport_total),
            'outcomes_learned': outcomes_learned,
            'fraud_signals_learned': fraud_signals,
            'salary_calibrations': salary_samples,
            'user_reported_accuracy_pct': accuracy_pct,
            'accuracy_votes': int(acc_total),
        }
