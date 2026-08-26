"""
services/fraud_service.py
==========================
Fraud Detection Service wrapping the trained Random Forest Classifier.
Computes class probability, label, and ML confidence score.
"""

import os
import pickle
import numpy as np
from typing import Dict, Any
from .job_schema import NormalizedJob

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class FraudDetectionService:
    def __init__(self, model_filename: str = "fake_detector.pkl"):
        self.model_path = os.path.join(BASE_DIR, model_filename)
        self.model = self._load_model()

    def _load_model(self):
        if not os.path.exists(self.model_path):
            return None
        try:
            with open(self.model_path, 'rb') as f:
                return pickle.load(f)
        except Exception as e:
            print(f"Error loading fraud model: {e}")
            return None

    def detect_fraud(self, job: NormalizedJob) -> Dict[str, Any]:
        if self.model is None:
            return {
                "error": "Fraud detection model (fake_detector.pkl) not loaded.",
                "success": False
            }

        feature_vector = job.to_feature_vector()
        prediction = int(self.model.predict(feature_vector)[0])
        probs = self.model.predict_proba(feature_vector)[0]
        confidence = round(float(probs[prediction] * 100), 2)
        fraud_probability = round(float(probs[1] * 100), 2)

        return {
            "success": True,
            "is_fake": bool(prediction == 1),
            "prediction_label": "FAKE JOB POSTING" if prediction == 1 else "GENUINE JOB POSTING",
            "confidence": confidence,
            "fraud_probability": fraud_probability
        }
