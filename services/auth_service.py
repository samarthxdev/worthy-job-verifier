"""
services/auth_service.py
========================
User authentication and persistent resume profile service backed by SQLite.
"""

import json
import re
import sqlite3
from typing import Any, Dict, Optional
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db_connection

EMAIL_REGEX = re.compile(r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$')


class AuthService:
    """Manages user accounts, credential verification, and saved user resumes."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path

    def register_user(self, name: str, email: str, password: str) -> Dict[str, Any]:
        clean_name = (name or '').strip()
        clean_email = (email or '').strip().lower()

        if len(clean_name) < 2:
            return {'success': False, 'code': 'INVALID_NAME', 'error': 'Name must be at least 2 characters.'}
        if not EMAIL_REGEX.match(clean_email):
            return {'success': False, 'code': 'INVALID_EMAIL', 'error': 'Please enter a valid email address.'}
        if not password or len(password) < 8:
            return {'success': False, 'code': 'WEAK_PASSWORD', 'error': 'Password must be at least 8 characters.'}

        pw_hash = generate_password_hash(password)
        try:
            with get_db_connection(self.db_path) as conn:
                cur = conn.execute(
                    "INSERT INTO users (email, name, password_hash) VALUES (?, ?, ?)",
                    (clean_email, clean_name, pw_hash)
                )
                user_id = cur.lastrowid
                row = conn.execute(
                    "SELECT id, email, name, created_at FROM users WHERE id = ?",
                    (user_id,)
                ).fetchone()
                return {'success': True, 'user': dict(row)}
        except sqlite3.IntegrityError:
            return {'success': False, 'code': 'EMAIL_EXISTS', 'error': 'An account with this email already exists.'}

    def authenticate_user(self, email: str, password: str) -> Dict[str, Any]:
        clean_email = (email or '').strip().lower()
        if not clean_email or not password:
            return {'success': False, 'code': 'INVALID_CREDENTIALS', 'error': 'Email and password are required.'}

        with get_db_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT id, email, name, password_hash, created_at FROM users WHERE email = ?",
                (clean_email,)
            ).fetchone()
            if not row or not check_password_hash(row['password_hash'], password):
                return {'success': False, 'code': 'INVALID_CREDENTIALS', 'error': 'Invalid email or password.'}

            return {
                'success': True,
                'user': {
                    'id': row['id'],
                    'email': row['email'],
                    'name': row['name'],
                    'created_at': row['created_at']
                }
            }

    def get_user_by_id(self, user_id: int) -> Optional[Dict[str, Any]]:
        with get_db_connection(self.db_path) as conn:
            row = conn.execute(
                "SELECT id, email, name, created_at FROM users WHERE id = ?",
                (user_id,)
            ).fetchone()
            return dict(row) if row else None

    def save_user_resume(
        self,
        user_id: int,
        raw_text: str,
        parsed_profile: Dict[str, Any],
        extraction_status: Optional[Dict[str, Any]] = None,
        title: str = 'Primary Resume'
    ) -> Dict[str, Any]:
        with get_db_connection(self.db_path) as conn:
            conn.execute(
                "UPDATE user_resumes SET is_active = 0 WHERE user_id = ? AND is_active = 1",
                (user_id,)
            )
            cur = conn.execute(
                """
                INSERT INTO user_resumes (
                    user_id, title, raw_text, parsed_profile_json, extraction_status_json, is_active
                ) VALUES (?, ?, ?, ?, ?, 1)
                """,
                (
                    user_id,
                    (title or 'Primary Resume')[:80],
                    raw_text,
                    json.dumps(parsed_profile),
                    json.dumps(extraction_status or {})
                )
            )
            resume_id = cur.lastrowid
            row = conn.execute("SELECT * FROM user_resumes WHERE id = ?", (resume_id,)).fetchone()
            return self._row_to_resume(row)

    def get_active_resume(self, user_id: int) -> Optional[Dict[str, Any]]:
        with get_db_connection(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT * FROM user_resumes
                WHERE user_id = ? AND is_active = 1
                ORDER BY id DESC LIMIT 1
                """,
                (user_id,)
            ).fetchone()
            return self._row_to_resume(row) if row else None

    def _row_to_resume(self, row) -> Dict[str, Any]:
        return {
            'id': row['id'],
            'user_id': row['user_id'],
            'title': row['title'],
            'raw_text': row['raw_text'],
            'candidate_profile': json.loads(row['parsed_profile_json']),
            'extraction_status': json.loads(row['extraction_status_json']),
            'created_at': row['created_at'],
            'updated_at': row['updated_at'],
        }
