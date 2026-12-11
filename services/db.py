"""
services/db.py
==============
Thread-safe SQLite persistence layer for Worthy.
Manages users, saved resumes/profiles, and job verification passports.
"""

import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator, Optional

DEFAULT_DB_PATH = os.environ.get(
    'WORTHY_DB_PATH',
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'worthy.db')
)

_init_lock = threading.Lock()
_initialized_paths = set()


def get_db_path(db_path: Optional[str] = None) -> str:
    return db_path or os.environ.get('WORTHY_DB_PATH') or DEFAULT_DB_PATH


def get_db_backend_info() -> dict:
    """Reports active persistence backend and optional Postgres DATABASE_URL readiness."""
    db_url = os.environ.get('DATABASE_URL', '').strip()
    is_pg = db_url.startswith(('postgres://', 'postgresql://'))
    return {
        'active_backend': 'sqlite',
        'postgres_configured': is_pg,
        'sqlite_path': os.path.abspath(get_db_path()),
    }


@contextmanager
def get_db_connection(db_path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    """Yields a SQLite connection with row_factory=sqlite3.Row and automatic commit/rollback."""
    target = get_db_path(db_path)
    ensure_db_initialized(target)
    conn = sqlite3.connect(target, timeout=15.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def ensure_db_initialized(db_path: Optional[str] = None) -> None:
    """Initializes SQLite tables and WAL mode once per database path."""
    target = os.path.abspath(get_db_path(db_path))
    if target in _initialized_paths:
        return

    with _init_lock:
        if target in _initialized_paths:
            return
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)

        conn = sqlite3.connect(target, timeout=15.0)
        try:
            conn.execute("PRAGMA journal_mode = WAL;")
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS user_resumes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT NOT NULL DEFAULT 'Primary Resume',
                    raw_text TEXT NOT NULL,
                    parsed_profile_json TEXT NOT NULL,
                    extraction_status_json TEXT NOT NULL DEFAULT '{}',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_user_resumes_user_active
                    ON user_resumes(user_id, is_active);

                CREATE TABLE IF NOT EXISTS job_passports (
                    passport_id TEXT PRIMARY KEY,
                    user_id INTEGER,
                    job_identity_json TEXT NOT NULL,
                    prediction_snapshot_json TEXT NOT NULL,
                    outcome_json TEXT NOT NULL,
                    analysis_feedback_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_job_passports_user
                    ON job_passports(user_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS user_roadmap_progress (
                    user_id INTEGER NOT NULL,
                    roadmap_slug TEXT NOT NULL,
                    node_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'todo',
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, roadmap_slug, node_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS adaptive_weights (
                    key TEXT PRIMARY KEY,
                    category TEXT NOT NULL,
                    pos_count REAL NOT NULL DEFAULT 0,
                    neg_count REAL NOT NULL DEFAULT 0,
                    sum_val REAL NOT NULL DEFAULT 0,
                    sample_count INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
            """)
            conn.commit()
        finally:
            conn.close()

        _initialized_paths.add(target)


def reset_db_cache_for_tests() -> None:
    """Clears initialized-path cache (useful when tests swap temporary DB files)."""
    with _init_lock:
        _initialized_paths.clear()


def migrate_legacy_json_if_needed(json_path: str, db_path: Optional[str] = None) -> int:
    """Imports existing records from data/job_outcomes.json into SQLite if not already present."""
    if not os.path.exists(json_path):
        return 0
    try:
        with open(json_path, 'r', encoding='utf-8') as f:
            legacy = json.load(f)
        if not isinstance(legacy, dict) or not legacy:
            return 0
    except Exception:
        return 0

    imported = 0
    with get_db_connection(db_path) as conn:
        for passport_id, rec in legacy.items():
            if not isinstance(rec, dict):
                continue
            exists = conn.execute(
                "SELECT 1 FROM job_passports WHERE passport_id = ?",
                (passport_id,)
            ).fetchone()
            if exists:
                continue
            conn.execute(
                """
                INSERT INTO job_passports (
                    passport_id, user_id, job_identity_json,
                    prediction_snapshot_json, outcome_json, analysis_feedback_json, created_at
                ) VALUES (?, NULL, ?, ?, ?, ?, ?)
                """,
                (
                    passport_id,
                    json.dumps(rec.get('job_identity', {})),
                    json.dumps(rec.get('prediction_snapshot', {})),
                    json.dumps(rec.get('outcome', {})),
                    json.dumps(rec.get('analysis_feedback', {})),
                    rec.get('created_at') or ''
                )
            )
            imported += 1
    return imported
