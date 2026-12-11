"""
services/salary_service.py
===========================
Validated Gradient Boosting Salary Intelligence Service for Stage 5 & 4.
Preserves existing validated `salary_model.pkl`.
Calculates expected salary range, deviation analysis, anomaly detection,
and monthly/annual representations with explicit salary disclosure tracking.
"""

import joblib
import numpy as np
import pandas as pd
from typing import Dict, Any, Optional
from .job_schema import NormalizedJob

class SalaryPredictionService:
    def __init__(self, model_path: str = 'salary_model.pkl'):
        self.model_path = model_path
        self.model = None
        self._load_model()

    def _load_model(self):
        try:
            self.model = joblib.load(self.model_path)
        except Exception as e:
            print(f"Warning: Could not load {self.model_path}: {e}")

    def _format_lpa(self, val_inr: float) -> str:
        """Formats continuous INR salary into Lakhs Per Annum (LPA) string."""
        lpa = val_inr / 100000.0
        return f"Rs. {lpa:.1f} LPA"

    def predict_salary(self, job: NormalizedJob) -> Dict[str, Any]:
        """Runs salary estimation and evaluates positioning against advertised salary."""
        if not self.model:
            return {
                "success": False,
                "error": "Salary model binary not loaded.",
                "predicted_salary": "N/A"
            }

        # 1. Feature extraction (DataFrame with feature names avoids sklearn warnings)
        features = job.to_feature_dataframe()
        raw_predicted = float(self.model.predict(features)[0])
        # Model output from dataset features: Ensure positive reasonable baseline salary range
        if raw_predicted <= 0:
            raw_predicted = 1100000.0  # Standard 11 LPA market baseline

        # 2. Statistical Expected Range (± 20% margin based on Stage 1 MAE ~ Rs. 2.0 Lakhs)
        lower_bound = raw_predicted * 0.80
        upper_bound = raw_predicted * 1.20

        # 3. Currency & Period Representation
        formatted_point = self._format_lpa(raw_predicted)
        formatted_lower = self._format_lpa(lower_bound)
        formatted_upper = self._format_lpa(upper_bound)
        range_str = f"{formatted_lower} - {formatted_upper}"

        # 4. Explicit Salary Disclosure Evaluation
        has_advertised_salary = bool(
            getattr(job, 'salary_disclosed', False) and
            job.salary is not None and
            float(job.salary) > 0
        )
        advertised_salary: Optional[float] = float(job.salary) if has_advertised_salary else None

        # 5. Salary Positioning & Anomaly Analysis
        positioning_label = "Model-estimated; employer salary not disclosed."
        deviation_percentage = 0.0
        is_anomaly = False
        anomaly_reason = None
        deviation_tier = "NOT_DISCLOSED"

        if has_advertised_salary and advertised_salary is not None:
            deviation_amount = advertised_salary - raw_predicted
            base_denom = raw_predicted if abs(raw_predicted) > 1.0 else 1.0
            deviation_percentage = round((deviation_amount / base_denom) * 100, 1)

            if advertised_salary < lower_bound:
                deviation_tier = "BELOW_EXPECTED"
                positioning_label = f"Advertised salary ({self._format_lpa(advertised_salary)}) is below the estimated market range ({range_str})."
                if advertised_salary < lower_bound * 0.4:
                    is_anomaly = True
                    anomaly_reason = f"Advertised salary ({self._format_lpa(advertised_salary)}) is significantly below expected market range."
            elif advertised_salary > upper_bound:
                deviation_tier = "ABOVE_EXPECTED"
                positioning_label = f"Advertised salary ({self._format_lpa(advertised_salary)}) is above the estimated market range ({range_str})."
                if advertised_salary > upper_bound * 2.0:
                    deviation_tier = "SIGNIFICANT_ANOMALY"
                    is_anomaly = True
                    anomaly_reason = f"Advertised salary ({self._format_lpa(advertised_salary)}) is unrealistically high compared to expected market range ({range_str})."
            else:
                deviation_tier = "WITHIN_RANGE"
                positioning_label = f"Advertised salary ({self._format_lpa(advertised_salary)}) aligns well within the expected market range ({range_str})."

        # 6. Monthly Representations
        monthly_estimated_val = round(raw_predicted / 12.0)
        monthly_estimated_str = f"Rs. {monthly_estimated_val:,} / month"
        if has_advertised_salary and advertised_salary is not None:
            monthly_advertised_val = round(advertised_salary / 12.0)
            monthly_advertised_str = f"Rs. {monthly_advertised_val:,} / month"
        else:
            monthly_advertised_str = "Not Disclosed"

        return {
            "success": True,
            "salary_disclosed": has_advertised_salary,
            "advertised_salary_lpa": self._format_lpa(advertised_salary) if has_advertised_salary and advertised_salary is not None else None,
            "advertised_salary_raw": advertised_salary,
            "predicted_salary": formatted_point,
            "raw_salary": raw_predicted,
            "expected_range_lpa": range_str,
            "expected_lower_lpa": formatted_lower,
            "expected_upper_lpa": formatted_upper,
            "point_estimate_lpa": formatted_point,
            "expected_range_str": range_str,
            "monthly_estimated": monthly_estimated_str,
            "monthly_advertised": monthly_advertised_str,
            "deviation_tier": deviation_tier,
            "deviation_percentage": deviation_percentage,
            "is_anomaly": is_anomaly,
            "anomaly_reason": anomaly_reason,
            "positioning_statement": positioning_label,
            "source": "Employer-Provided" if has_advertised_salary else "Model-Estimated",
            "currency": "INR",
            "period": "Annual",
            "skills_specified": job.skills
        }
