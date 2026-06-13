"""Learning records storage — SQLite CRUD."""
from __future__ import annotations
import sqlite3
from typing import Optional
from loguru import logger


class LearningStore:
    """Store for learning records from execution feedback."""

    def __init__(self, db_path: str = "data/platform.db"):
        self._db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._ensure_table()

    def _ensure_table(self):
        """Create table if not exists."""
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS learning_records (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                exec_id         TEXT,
                update_type     TEXT NOT NULL,
                update_detail   TEXT NOT NULL,
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._conn.commit()

    def insert(self, exec_id: str = "", update_type: str = "",
               update_detail: str = "") -> int:
        """Insert a learning record, return record_id."""
        cursor = self._conn.execute(
            """INSERT INTO learning_records (exec_id, update_type, update_detail)
               VALUES (?, ?, ?)""",
            (exec_id, update_type, update_detail)
        )
        self._conn.commit()
        return cursor.lastrowid

    def list_by_type(self, update_type: str, limit: int = 100) -> list[dict]:
        """List learning records by type."""
        rows = self._conn.execute(
            """SELECT * FROM learning_records
               WHERE update_type = ? ORDER BY id DESC LIMIT ?""",
            (update_type, limit)
        ).fetchall()
        return [dict(r) for r in rows]

    def list_recent(self, limit: int = 20) -> list[dict]:
        """List recent learning records."""
        rows = self._conn.execute(
            "SELECT * FROM learning_records ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        """Close database connection."""
        self._conn.close()
