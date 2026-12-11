"""
services/feedback_store.py
===========================
Phase 6 Real-World Outcome Feedback & Persistence Store for Worthy.
Backed by thread-safe SQLite (`services/db.py`) with legacy JSON migration.
Maintains strict separation between:
1. PREDICTION SNAPSHOT: Immutable data calculated at analysis time.
2. REAL-WORLD OUTCOME: User-reported application, recruitment, and safety outcomes.
3. ANALYSIS FEEDBACK: User feedback regarding model usefulness & accuracy.
"""

import os
import json
import time
from typing import Dict, List, Any, Optional

from .db import get_db_connection, get_db_path, migrate_legacy_json_if_needed


class JobFeedbackStore:
    """Thread-safe SQLite persistence manager for predictions, outcomes, and feedback."""

    def __init__(self, data_file: str = 'data/job_outcomes.json', db_path: Optional[str] = None):
        self.data_file = data_file
        if db_path:
            self.db_path = db_path
        elif data_file != 'data/job_outcomes.json':
            base, _ = os.path.splitext(data_file)
            self.db_path = f"{base}.db"
        else:
            self.db_path = get_db_path()
        self._ensure_storage()

    def _ensure_storage(self):
        migrate_legacy_json_if_needed(self.data_file, self.db_path)

    def _row_to_record(self, row) -> Dict[str, Any]:
        return {
            "passport_id": row["passport_id"],
            "user_id": row["user_id"],
            "created_at": row["created_at"],
            "job_identity": json.loads(row["job_identity_json"]),
            "prediction_snapshot": json.loads(row["prediction_snapshot_json"]),
            "outcome": json.loads(row["outcome_json"]),
            "analysis_feedback": json.loads(row["analysis_feedback_json"]),
        }

    def _load_db(self) -> Dict[str, Any]:
        try:
            with get_db_connection(self.db_path) as conn:
                rows = conn.execute("SELECT * FROM job_passports").fetchall()
                return {row["passport_id"]: self._row_to_record(row) for row in rows}
        except Exception as e:
            print(f"Error loading {self.db_path}: {e}")
            return {}

    def save_prediction_snapshot(
        self,
        passport_id: str,
        job_identity: Dict[str, Any],
        decision_report: Dict[str, Any],
        matrix_data: Dict[str, Any],
        safety_info: Dict[str, Any],
        salary_info: Dict[str, Any],
        match_result: Dict[str, Any],
        user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        """Saves an immutable prediction snapshot taken at job analysis time."""
        with get_db_connection(self.db_path) as conn:
            existing = conn.execute(
                "SELECT * FROM job_passports WHERE passport_id = ?",
                (passport_id,)
            ).fetchone()
            if existing:
                if user_id is not None and existing["user_id"] is None:
                    conn.execute(
                        "UPDATE job_passports SET user_id = ? WHERE passport_id = ?",
                        (user_id, passport_id)
                    )
                    updated = conn.execute(
                        "SELECT * FROM job_passports WHERE passport_id = ?",
                        (passport_id,)
                    ).fetchone()
                    return self._row_to_record(updated)
                return self._row_to_record(existing)

            created_at = time.strftime("%Y-%m-%d %H:%M:%S")
            snapshot = {
                "verdict": decision_report.get('verdict'),
                "application_score": decision_report.get('application_score'),
                "risk_level": safety_info.get('risk_level', 'LOW RISK'),
                "safety_score": safety_info.get('job_safety_score', 100),
                "candidate_match_score": match_result.get('candidate_match_score'),
                "advertised_salary": salary_info.get('advertised_salary_lpa'),
                "expected_salary_range": salary_info.get('expected_range_lpa'),
                "quadrant": matrix_data.get('quadrant')
            }
            outcome = {
                "application_status": "NOT_REPORTED",
                "recruitment_status": "NOT_REPORTED",
                "safety_reported": "NOT_REPORTED",
                "confidence": "UNSPECIFIED",
                "timeline": []
            }
            feedback = {
                "useful": None,
                "inaccurate_areas": [],
                "comments": None,
                "reported_at": None
            }

            conn.execute(
                """
                INSERT INTO job_passports (
                    passport_id, user_id, job_identity_json,
                    prediction_snapshot_json, outcome_json, analysis_feedback_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    passport_id,
                    user_id,
                    json.dumps(job_identity),
                    json.dumps(snapshot),
                    json.dumps(outcome),
                    json.dumps(feedback),
                    created_at
                )
            )
            return {
                "passport_id": passport_id,
                "user_id": user_id,
                "created_at": created_at,
                "job_identity": job_identity,
                "prediction_snapshot": snapshot,
                "outcome": outcome,
                "analysis_feedback": feedback,
            }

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
        with get_db_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM job_passports WHERE passport_id = ?",
                (passport_id,)
            ).fetchone()
            if not row:
                return {"success": False, "error": f"Analysis Passport '{passport_id}' not found."}

            record = self._row_to_record(row)
            outcome = record.get('outcome', {
                "application_status": "NOT_REPORTED",
                "recruitment_status": "NOT_REPORTED",
                "safety_reported": "NOT_REPORTED",
                "confidence": "UNSPECIFIED",
                "timeline": []
            })

            timestamp = time.strftime("%Y-%m-%d %H:%M:%S")

            if application_status:
                outcome['application_status'] = application_status
                outcome['timeline'].append({
                    "stage": "APPLICATION",
                    "status": application_status,
                    "timestamp": timestamp,
                    "notes": user_notes
                })

            if recruitment_status:
                outcome['recruitment_status'] = recruitment_status
                outcome['timeline'].append({
                    "stage": "RECRUITMENT",
                    "status": recruitment_status,
                    "timestamp": timestamp,
                    "notes": user_notes
                })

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

            conn.execute(
                "UPDATE job_passports SET outcome_json = ? WHERE passport_id = ?",
                (json.dumps(outcome), passport_id)
            )
            record['outcome'] = outcome
            return {"success": True, "record": record}

    def record_analysis_feedback(
        self,
        passport_id: str,
        useful: bool,
        inaccurate_areas: Optional[List[str]] = None,
        comments: Optional[str] = None
    ) -> Dict[str, Any]:
        """Records user feedback on recommendation accuracy separately from outcomes."""
        with get_db_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM job_passports WHERE passport_id = ?",
                (passport_id,)
            ).fetchone()
            if not row:
                return {"success": False, "error": f"Analysis Passport '{passport_id}' not found."}

            record = self._row_to_record(row)
            feedback = {
                "useful": useful,
                "inaccurate_areas": inaccurate_areas or [],
                "comments": comments or "",
                "reported_at": time.strftime("%Y-%m-%d %H:%M:%S")
            }
            conn.execute(
                "UPDATE job_passports SET analysis_feedback_json = ? WHERE passport_id = ?",
                (json.dumps(feedback), passport_id)
            )
            record['analysis_feedback'] = feedback
            return {"success": True, "record": record}

    def get_record(self, passport_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves persistent record for a given passport ID."""
        with get_db_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT * FROM job_passports WHERE passport_id = ?",
                (passport_id,)
            ).fetchone()
            return self._row_to_record(row) if row else None

    def get_user_passports(self, user_id: int, limit: int = 20) -> List[Dict[str, Any]]:
        """Retrieves recent job passports belonging to a specific user."""
        with get_db_connection(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT * FROM job_passports
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (user_id, limit)
            ).fetchall()
            return [self._row_to_record(r) for r in rows]
