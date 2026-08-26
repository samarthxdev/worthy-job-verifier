"""
services/historical_salary_service.py
======================================
Phase 8 Historical Salary Intelligence Service for JobGuard.
Provides market context, normalization, experience-adjusted benchmarking,
sample-size thresholds, positioning classification, and salary anomaly detection.

Principles:
1. Does NOT replace or retrain the existing Gradient Boosting salary model.
2. Normalizes LPA, monthly, annual, Lakhs, Crores, and raw ranges to Annual INR.
3. Classifies Market Position: ABOVE_EXPECTED, WITHIN_EXPECTED, BELOW_EXPECTED, NOT_DISCLOSED.
4. Evaluates Sample Size Confidence (<5 Insufficient, 5-19 Limited, 20+ Strong).
5. Separates Salary Anomaly from Fraud Detection (high salary is NOT automatically fraud).
6. Preserves User Privacy (strictly aggregated metrics).
"""

import re
from typing import Dict, List, Any, Optional, Tuple
from .feedback_store import JobFeedbackStore

class HistoricalSalaryService:
    """Calculates salary normalization, market comparison, and historical benchmarks."""

    def __init__(self, feedback_store: Optional[JobFeedbackStore] = None):
        self.feedback_store = feedback_store or JobFeedbackStore()

    def normalize_salary_text(self, val_any: Any) -> Tuple[Optional[float], Optional[float], str]:
        """
        Normalizes salary inputs (numbers, LPA text, ranges) to Annual INR.
        Returns: (min_annual_inr, max_annual_inr, display_text)
        """
        if val_any is None or val_any == '' or val_any == 'Not provided' or val_any == 'Not disclosed':
            return None, None, "Not provided"

        s = str(val_any).strip().lower()

        # Handle numeric input directly
        if isinstance(val_any, (int, float)):
            if val_any <= 0 or val_any == 500000.0:  # Default placeholder check
                return None, None, "Not provided"
            annual = float(val_any)
            lpa = annual / 100000.0
            return annual, annual, f"Rs. {lpa:.1f} LPA"

        # Check LPA notation (e.g. "12-18 lpa" or "12 lpa")
        lpa_range_match = re.search(r'([\d\.]+)\s*[\-\–\to]+\s*([\d\.]+)\s*lpa', s)
        if lpa_range_match:
            min_lpa = float(lpa_range_match.group(1))
            max_lpa = float(lpa_range_match.group(2))
            return min_lpa * 100000.0, max_lpa * 100000.0, f"Rs. {min_lpa:.1f} - {max_lpa:.1f} LPA"

        single_lpa_match = re.search(r'([\d\.]+)\s*lpa', s)
        if single_lpa_match:
            lpa = float(single_lpa_match.group(1))
            return lpa * 100000.0, lpa * 100000.0, f"Rs. {lpa:.1f} LPA"

        # Monthly check
        monthly_match = re.search(r'([\d\.,]+)\s*/?\s*month', s)
        if monthly_match:
            monthly_val = float(re.sub(r'[^\d\.]', '', monthly_match.group(1)))
            annual = monthly_val * 12.0
            lpa = annual / 100000.0
            return annual, annual, f"Rs. {lpa:.1f} LPA ({monthly_val:,.0f}/month)"

        # Raw numeric fallback
        nums = [float(x) for x in re.findall(r'[\d\.]+', s) if float(x) > 0]
        if len(nums) == 2:
            min_val = nums[0] if nums[0] > 100 else nums[0] * 100000.0
            max_val = nums[1] if nums[1] > 100 else nums[1] * 100000.0
            return min_val, max_val, f"Rs. {min_val/100000.0:.1f} - {max_val/100000.0:.1f} LPA"
        elif len(nums) == 1:
            val = nums[0] if nums[0] > 100 else nums[0] * 100000.0
            return val, val, f"Rs. {val/100000.0:.1f} LPA"

        return None, None, "Not provided"

    def analyze_historical_salary(
        self,
        job_info: Dict[str, Any],
        model_predicted_lpa: float,
        model_range_str: str,
        advertised_lpa_str: Optional[str] = None
    ) -> Dict[str, Any]:
        """Compares advertised and predicted salary against historical JobGuard analyses."""
        raw_sal = advertised_lpa_str or job_info.get('salary') or job_info.get('advertised_salary')
        adv_min, adv_max, adv_text = self.normalize_salary_text(raw_sal)

        curr_title = (job_info.get('job_title') or '').lower().strip()
        curr_exp = (job_info.get('experience') or 'Entry Level').lower().strip()
        curr_remote = str(job_info.get('remote')) in ['1', 'Remote', 'Yes']

        db = self.feedback_store._load_db()

        matching_salaries = []

        for passport_id, record in db.items():
            identity = record.get('job_identity', {})
            snap = record.get('prediction_snapshot', {})

            hist_title = (identity.get('job_title') or '').lower().strip()
            hist_exp = (identity.get('experience_required') or '').lower().strip()

            # Check if title & experience level match
            if curr_title and hist_title and (curr_title in hist_title or hist_title in curr_title):
                if not curr_exp or not hist_exp or curr_exp == hist_exp:
                    hist_adv = snap.get('advertised_salary')
                    h_min, h_max, _ = self.normalize_salary_text(hist_adv)
                    if h_min:
                        matching_salaries.append((h_min + h_max) / 2.0)

        sample_size = len(matching_salaries)

        # Evaluate Sample Size & Historical Range
        if sample_size < 5:
            sample_confidence = "INSUFFICIENT"
            historical_range_str = "Not enough historical data for a reliable market comparison."
            hist_avg_lpa = None
        elif sample_size < 20:
            sample_confidence = "LIMITED"
            min_lpa = min(matching_salaries) / 100000.0
            max_lpa = max(matching_salaries) / 100000.0
            hist_avg_lpa = (sum(matching_salaries) / sample_size) / 100000.0
            historical_range_str = f"Rs. {min_lpa:.1f} - {max_lpa:.1f} LPA (Based on {sample_size} JobGuard observations)"
        else:
            sample_confidence = "STRONG"
            min_lpa = min(matching_salaries) / 100000.0
            max_lpa = max(matching_salaries) / 100000.0
            hist_avg_lpa = (sum(matching_salaries) / sample_size) / 100000.0
            historical_range_str = f"Rs. {min_lpa:.1f} - {max_lpa:.1f} LPA (Based on a larger sample of {sample_size} observations)"

        # Positioning Evaluation
        pred_annual = model_predicted_lpa * 100000.0
        exp_lower = pred_annual * 0.75
        exp_upper = pred_annual * 1.30

        if not adv_min or adv_text == 'Not provided':
            position = "NOT_DISCLOSED"
            position_label = "NOT DISCLOSED"
            interpretation = "Advertised salary not disclosed in job posting. JobGuard model estimate provided below."
            is_anomaly = False
            adv_text = "Not provided"
        else:
            adv_avg = (adv_min + adv_max) / 2.0
            if adv_avg > exp_upper:
                position = "ABOVE_EXPECTED"
                position_label = "ABOVE EXPECTED"
                interpretation = f"Advertised compensation ({adv_text}) is significantly above the expected market range for this experience level."
                is_anomaly = adv_avg > (pred_annual * 1.75)  # Salary Anomaly Flag (> 75% above model estimate)
            elif adv_avg < exp_lower:
                position = "BELOW_EXPECTED"
                position_label = "BELOW EXPECTED"
                interpretation = f"Advertised compensation ({adv_text}) is below the expected market range for this role."
                is_anomaly = False
            else:
                position = "WITHIN_EXPECTED"
                position_label = "WITHIN EXPECTED"
                interpretation = f"Advertised compensation ({adv_text}) falls reasonably within the expected market range."
                is_anomaly = False

        return {
            "advertised_salary": adv_text,
            "advertised_annual_min": adv_min,
            "advertised_annual_max": adv_max,
            "model_predicted_salary": f"Rs. {model_predicted_lpa:.1f} LPA",
            "model_expected_range": model_range_str,
            "position": position,
            "position_label": position_label,
            "interpretation": interpretation,
            "sample_size": sample_size,
            "sample_confidence": sample_confidence,
            "historical_range": historical_range_str,
            "is_anomaly": is_anomaly,
            "anomaly_warning": "Salary Anomaly: Advertised pay is unusually high compared to market norms." if is_anomaly else None
        }
