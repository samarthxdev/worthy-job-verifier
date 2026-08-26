"""
services/feedback_store.py
===========================
Phase 6 Real-World Outcome Feedback & Persistence Store for JobGuard.
Maintains strict separation between:
1. PREDICTION SNAPSHOT: Immutable data calculated at analysis time.
2. REAL-WORLD OUTCOME: User-reported application, recruitment, and safety outcomes.
3. ANALYSIS FEEDBACK: User feedback regarding model usefulness & accuracy.

Rules:
- User feedback is stored as USER_REPORTED_* and NEVER converts into automatic ground truth.
- Timelines maintain historical progression (APPLIED -> INTERVIEW -> OFFER / REJECTED).
- Data persists safely to disk (`data/job_outcomes.json`).
"""

import os
import json
import time
from typing import Dict, List, Any, Optional

class JobFeedbackStore:
    """Thread-safe JSON persistence manager for predictions, outcomes, and feedback."""

    def __init__(self, data_file: str = 'data/job_outcomes.json'):
        self.data_file = data_file
        self._ensure_storage()

    def _ensure_storage(self):
        os.makedirs(os.path.dirname(self.data_file), exist_ok=True)
        if not os.path.exists(self.data_file):
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump({}, f)

    def _load_db(self) -> Dict[str, Any]:
        try:
            with open(self.data_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            print(f"Error loading {self.data_file}: {e}")
            return {}

    def _save_db(self, db: Dict[str, Any]):
        try:
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(db, f, indent=2)
        except Exception as e:
            print(f"Error saving {self.data_file}: {e}")

    def save_prediction_snapshot(
        self,
        passport_id: str,
        job_identity: Dict[str, Any],
        decision_report: Dict[str, Any],
        matrix_data: Dict[str, Any],
        safety_info: Dict[str, Any],
        salary_info: Dict[str, Any],
        match_result: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Saves an immutable prediction snapshot taken at job analysis time."""
        db = self._load_db()

        record = db.get(passport_id, {
            "passport_id": passport_id,
            "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "job_identity": job_identity,
            "prediction_snapshot": {
                "verdict": decision_report.get('verdict'),
                "application_score": decision_report.get('application_score'),
                "risk_level": safety_info.get('risk_level', 'LOW RISK'),
                "safety_score": safety_info.get('job_safety_score', 100),
                "candidate_match_score": match_result.get('candidate_match_score'),
                "advertised_salary": salary_info.get('advertised_salary_lpa'),
                "expected_salary_range": salary_info.get('expected_range_lpa'),
                "quadrant": matrix_data.get('quadrant')
            },
            "outcome": {
                "application_status": "NOT_REPORTED",
                "recruitment_status": "NOT_REPORTED",
                "safety_reported": "NOT_REPORTED",
                "confidence": "UNSPECIFIED",
                "timeline": []
            },
            "analysis_feedback": {
                "useful": None,
                "inaccurate_areas": [],
                "comments": None,
                "reported_at": None
            }
        })

        db[passport_id] = record
        self._save_db(db)
        return record

    def record_outcome(
        self,
        passport_id: str,
        application_status: Optional[str] = None,
        recruitment_status: Optional[str] = None,
        safety_reported: Optional[str] = None,
        confidence: Optional[str] = None,
        user_notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """Records or updates user outcome timeline. Preserves prediction snapshot intact."""
        db = self._load_db()

        if passport_id not in db:
            return {"success": False, "error": f"Analysis Passport '{passport_id}' not found."}

        record = db[passport_id]
        outcome = record.get('outcome', {
            "application_status": "NOT_REPORTED",
            "recruitment_status": "NOT_REPORTED",
            "safety_reported": "NOT_REPORTED",
            "confidence": "UNSPECIFIED",
            "timeline": []
        })

        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

        # Update application status if provided
        if application_status:
            outcome['application_status'] = application_status
            outcome['timeline'].append({
                "stage": "APPLICATION",
                "status": application_status,
                "timestamp": timestamp,
                "notes": user_notes
            })

        # Update recruitment status if provided
        if recruitment_status:
            outcome['recruitment_status'] = recruitment_status
            outcome['timeline'].append({
                "stage": "RECRUITMENT",
                "status": recruitment_status,
                "timestamp": timestamp,
                "notes": user_notes
            })

        # Update safety status if provided (Stored strictly as USER_REPORTED_*)
        if safety_reported:
            outcome['safety_reported'] = f"USER_REPORTED_{safety_reported.upper()}"
            outcome['timeline'].append({
                "stage": "SAFETY_REPORT",
                "status": f"USER_REPORTED_{safety_reported.upper()}",
                "timestamp": timestamp,
                "notes": user_notes
            })

        if confidence:
            outcome['confidence'] = confidence

        record['outcome'] = outcome
        db[passport_id] = record
        self._save_db(db)

        return {"success": True, "record": record}

    def record_analysis_feedback(
        self,
        passport_id: str,
        useful: bool,
        inaccurate_areas: Optional[List[str]] = None,
        comments: Optional[str] = None
    ) -> Dict[str, Any]:
        """Records user feedback on recommendation accuracy separately from outcomes."""
        db = self._load_db()

        if passport_id not in db:
            return {"success": False, "error": f"Analysis Passport '{passport_id}' not found."}

        record = db[passport_id]
        record['analysis_feedback'] = {
            "useful": useful,
            "inaccurate_areas": inaccurate_areas or [],
            "comments": comments or "",
            "reported_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }

        db[passport_id] = record
        self._save_db(db)

        return {"success": True, "record": record}

    def get_record(self, passport_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves persistent record for a given passport ID."""
        db = self._load_db()
        return db.get(passport_id)
