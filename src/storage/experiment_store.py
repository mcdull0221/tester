"""ExperimentStore — execution history, snapshots, patterns, bugs."""
from __future__ import annotations
import sqlite3
from datetime import datetime
from typing import Optional
from loguru import logger


class ExperimentStore:
    """SQLite storage for exploration/execution results."""

    def __init__(self, db_path: str = "data/experiment.db"):
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS execution_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module TEXT, url TEXT, status TEXT DEFAULT 'running',
                total_cases INTEGER DEFAULT 0, passed INTEGER DEFAULT 0,
                failed INTEGER DEFAULT 0, created_at TEXT, updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS execution_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER, case_name TEXT, priority TEXT,
                step_num INTEGER, action TEXT, target TEXT, expected TEXT,
                executed INTEGER DEFAULT 0, passed INTEGER DEFAULT 0,
                error TEXT, created_at TEXT,
                FOREIGN KEY (run_id) REFERENCES execution_runs(id)
            );
            CREATE TABLE IF NOT EXISTS page_snapshots (
                url TEXT PRIMARY KEY, title TEXT, element_count INTEGER,
                screenshot_path TEXT, page_hash TEXT, updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS snapshot_changes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT, change_type TEXT, old_value TEXT, new_value TEXT,
                detected_at TEXT
            );
            CREATE TABLE IF NOT EXISTS patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pattern_type TEXT, description TEXT, page_url TEXT,
                frequency INTEGER DEFAULT 1, created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS bugs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT, severity TEXT, page_url TEXT,
                description TEXT, status TEXT DEFAULT 'open',
                discovered_at TEXT
            );
        """)

    # ── Execution Runs ──
    def create_run(self, module: str, url: str) -> int:
        now = datetime.now().isoformat()
        cur = self._conn.execute(
            "INSERT INTO execution_runs (module, url, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (module, url, now, now))
        self._conn.commit()
        return cur.lastrowid

    def update_run(self, run_id: int, **kwargs):
        sets = ", ".join(f"{k} = ?" for k in kwargs)
        vals = list(kwargs.values()) + [run_id]
        self._conn.execute(f"UPDATE execution_runs SET {sets}, updated_at = datetime('now') WHERE id = ?", vals)
        self._conn.commit()

    def get_run(self, run_id: int) -> Optional[dict]:
        row = self._conn.execute("SELECT * FROM execution_runs WHERE id = ?", (run_id,)).fetchone()
        return dict(row) if row else None

    def list_runs(self, limit: int = 50) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM execution_runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # ── Execution Steps ──
    def add_step(self, run_id: int, case_name: str, priority: str,
                 step_num: int, action: str, target: str, expected: str,
                 executed: bool = False, passed: bool = False, error: str = "") -> int:
        cur = self._conn.execute(
            "INSERT INTO execution_steps (run_id, case_name, priority, step_num, action, target, expected, executed, passed, error, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (run_id, case_name, priority, step_num, action, target, expected, int(executed), int(passed), error, datetime.now().isoformat()))
        self._conn.commit()
        return cur.lastrowid

    def get_steps_for_run(self, run_id: int) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM execution_steps WHERE run_id = ? ORDER BY step_num", (run_id,)).fetchall()
        return [{**dict(r), "executed": bool(r["executed"]), "passed": bool(r["passed"])} for r in rows]

    # ── Page Snapshots ──
    def upsert_snapshot(self, url: str, title: str, element_count: int,
                        screenshot_path: str, page_hash: str):
        now = datetime.now().isoformat()
        self._conn.execute(
            "INSERT OR REPLACE INTO page_snapshots (url, title, element_count, screenshot_path, page_hash, updated_at) VALUES (?,?,?,?,?,?)",
            (url, title, element_count, screenshot_path, page_hash, now))
        self._conn.commit()

    def get_snapshot(self, url: str) -> Optional[dict]:
        row = self._conn.execute("SELECT * FROM page_snapshots WHERE url = ?", (url,)).fetchone()
        return dict(row) if row else None

    def compare_snapshot(self, url: str, title: str, element_count: int, page_hash: str) -> list[dict]:
        old = self.get_snapshot(url)
        if not old:
            return []
        changes = []
        if old["title"] != title:
            changes.append({"url": url, "change_type": "title_changed", "old_value": old["title"], "new_value": title})
        if old["element_count"] != element_count:
            changes.append({"url": url, "change_type": "element_count_changed", "old_value": str(old["element_count"]), "new_value": str(element_count)})
        if old["page_hash"] != page_hash:
            changes.append({"url": url, "change_type": "content_changed", "old_value": old["page_hash"], "new_value": page_hash})
        for c in changes:
            self._conn.execute("INSERT INTO snapshot_changes (url, change_type, old_value, new_value, detected_at) VALUES (?,?,?,?,?)",
                               (c["url"], c["change_type"], c["old_value"], c["new_value"], datetime.now().isoformat()))
        self._conn.commit()
        self.upsert_snapshot(url, title, element_count, "", page_hash)
        return changes

    # ── Patterns ──
    def add_pattern(self, pattern_type: str, description: str, page_url: str, frequency: int = 1) -> int:
        cur = self._conn.execute(
            "INSERT INTO patterns (pattern_type, description, page_url, frequency, created_at) VALUES (?,?,?,?,?)",
            (pattern_type, description, page_url, frequency, datetime.now().isoformat()))
        self._conn.commit()
        return cur.lastrowid

    def get_pattern(self, pattern_id: int) -> Optional[dict]:
        row = self._conn.execute("SELECT * FROM patterns WHERE id = ?", (pattern_id,)).fetchone()
        return dict(row) if row else None

    def get_patterns_for_page(self, page_url: str) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM patterns WHERE page_url = ?", (page_url,)).fetchall()
        return [dict(r) for r in rows]

    def increment_pattern(self, pattern_id: int):
        self._conn.execute("UPDATE patterns SET frequency = frequency + 1 WHERE id = ?", (pattern_id,))
        self._conn.commit()

    # ── Bugs ──
    def add_bug(self, title: str, severity: str, page_url: str, description: str = "") -> int:
        cur = self._conn.execute(
            "INSERT INTO bugs (title, severity, page_url, description, discovered_at) VALUES (?,?,?,?,?)",
            (title, severity, page_url, description, datetime.now().isoformat()))
        self._conn.commit()
        return cur.lastrowid

    def get_bugs_for_page(self, page_url: str) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM bugs WHERE page_url = ?", (page_url,)).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        self._conn.close()
