"""Assertion results and baselines storage — SQLite CRUD."""
from __future__ import annotations
import sqlite3
from typing import Optional
from loguru import logger


class AssertionStore:
    """Store for assertion results and baselines."""

    def __init__(self, db_path: str = "data/platform.db"):
        self._db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._ensure_tables()

    def _ensure_tables(self):
        """Create tables if not exists."""
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS assertion_results (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                exec_id         TEXT NOT NULL,
                case_id         TEXT NOT NULL,
                step_no         INTEGER NOT NULL,
                assertion_text  TEXT NOT NULL,
                passed          BOOLEAN NOT NULL,
                level           TEXT NOT NULL,
                confidence      REAL,
                screenshot_path TEXT,
                deviation_score REAL,
                vl_reasoning    TEXT,
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS assertion_baselines (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id         TEXT NOT NULL,
                step_no         INTEGER NOT NULL,
                assertion_text  TEXT NOT NULL,
                baseline_image  TEXT,
                assertion_level TEXT NOT NULL,
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._conn.commit()

    def insert_result(self, exec_id: str, case_id: str, step_no: int,
                      assertion_text: str, passed: bool, level: str,
                      confidence: float = 0.0, screenshot_path: str = "",
                      deviation_score: float = 0.0,
                      vl_reasoning: str = "") -> int:
        """Insert an assertion result, return result_id."""
        cursor = self._conn.execute(
            """INSERT INTO assertion_results
               (exec_id, case_id, step_no, assertion_text, passed, level,
                confidence, screenshot_path, deviation_score, vl_reasoning)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (exec_id, case_id, step_no, assertion_text, passed, level,
             confidence, screenshot_path, deviation_score, vl_reasoning)
        )
        self._conn.commit()
        return cursor.lastrowid

    def insert_baseline(self, case_id: str, step_no: int,
                        assertion_text: str, baseline_image: str,
                        assertion_level: str) -> int:
        """Insert or update an assertion baseline."""
        existing = self.get_baseline(case_id, step_no)
        if existing:
            self._conn.execute(
                """UPDATE assertion_baselines
                   SET assertion_text = ?, baseline_image = ?,
                       assertion_level = ?, updated_at = CURRENT_TIMESTAMP
                   WHERE case_id = ? AND step_no = ?""",
                (assertion_text, baseline_image, assertion_level, case_id, step_no)
            )
        else:
            self._conn.execute(
                """INSERT INTO assertion_baselines
                   (case_id, step_no, assertion_text, baseline_image, assertion_level)
                   VALUES (?, ?, ?, ?, ?)""",
                (case_id, step_no, assertion_text, baseline_image, assertion_level)
            )
        self._conn.commit()
        return existing["id"] if existing else self._conn.execute(
            "SELECT last_insert_rowid()"
        ).fetchone()[0]

    def get_baseline(self, case_id: str, step_no: int) -> Optional[dict]:
        """Get baseline by case_id and step_no."""
        row = self._conn.execute(
            "SELECT * FROM assertion_baselines WHERE case_id = ? AND step_no = ?",
            (case_id, step_no)
        ).fetchone()
        return dict(row) if row else None

    def list_results_by_exec(self, exec_id: str) -> list[dict]:
        """List assertion results for an execution."""
        rows = self._conn.execute(
            "SELECT * FROM assertion_results WHERE exec_id = ? ORDER BY step_no",
            (exec_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        """Close database connection."""
        self._conn.close()
