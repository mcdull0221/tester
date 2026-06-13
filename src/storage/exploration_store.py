"""Exploration report storage — SQLite CRUD for exploration reports."""
from __future__ import annotations
import sqlite3
from typing import Optional
from loguru import logger


class ExplorationStore:
    """Store for AI exploration reports."""

    def __init__(self, db_path: str = "data/platform.db"):
        self._db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._ensure_table()

    def _ensure_table(self):
        """Create table if not exists."""
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS exploration_reports (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                module_name     TEXT NOT NULL,
                url             TEXT NOT NULL,
                page_graph      TEXT,
                test_points     TEXT,
                suggested_cases TEXT,
                pokb_updates    TEXT,
                created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        self._conn.commit()

    def insert(self, module_name: str, url: str, page_graph: str = "",
               test_points: str = "", suggested_cases: str = "",
               pokb_updates: str = "") -> int:
        """Insert an exploration report, return report_id."""
        cursor = self._conn.execute(
            """INSERT INTO exploration_reports
               (module_name, url, page_graph, test_points, suggested_cases, pokb_updates)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (module_name, url, page_graph, test_points, suggested_cases, pokb_updates)
        )
        self._conn.commit()
        return cursor.lastrowid

    def get(self, report_id: int) -> Optional[dict]:
        """Get a single exploration report by ID."""
        row = self._conn.execute(
            "SELECT * FROM exploration_reports WHERE id = ?", (report_id,)
        ).fetchone()
        return dict(row) if row else None

    def list_recent(self, limit: int = 20) -> list[dict]:
        """List recent exploration reports, newest first."""
        rows = self._conn.execute(
            "SELECT * FROM exploration_reports ORDER BY id DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def delete(self, report_id: int):
        """Delete an exploration report."""
        self._conn.execute("DELETE FROM exploration_reports WHERE id = ?", (report_id,))
        self._conn.commit()

    def close(self):
        """Close database connection."""
        self._conn.close()
