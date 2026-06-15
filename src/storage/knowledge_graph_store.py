"""Knowledge Graph SQLite storage for exploratory testing."""
from __future__ import annotations
import sqlite3
from typing import Optional
from loguru import logger


class KnowledgeGraphStore:
    """SQLite storage for the three-layer test knowledge graph."""

    def __init__(self, db_path: str = "data/knowledge_graph.db"):
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS page_nodes (
                url TEXT PRIMARY KEY,
                title TEXT,
                page_type TEXT,
                element_count INTEGER DEFAULT 0,
                depth_score REAL DEFAULT 0.0,
                explored_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS navigation_edges (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_url TEXT,
                target_url TEXT,
                trigger_description TEXT,
                discovered_at TEXT,
                FOREIGN KEY (source_url) REFERENCES page_nodes(url),
                FOREIGN KEY (target_url) REFERENCES page_nodes(url)
            );
            CREATE TABLE IF NOT EXISTS test_cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT,
                priority TEXT,
                source TEXT,
                page_url TEXT,
                steps_json TEXT,
                exploration_path TEXT,
                created_at TEXT
            );
            CREATE TABLE IF NOT EXISTS bugs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT,
                severity TEXT,
                page_url TEXT,
                description TEXT,
                discovered_at TEXT
            );
        """)

    def add_page_node(self, url: str, title: str, page_type: str,
                      element_count: int = 0, depth_score: float = 0.0):
        from datetime import datetime
        now = datetime.now().isoformat()
        self._conn.execute(
            "INSERT OR REPLACE INTO page_nodes (url, title, page_type, element_count, depth_score, explored_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (url, title, page_type, element_count, depth_score, now, now),
        )
        self._conn.commit()

    def get_page_node(self, url: str) -> Optional[dict]:
        row = self._conn.execute("SELECT * FROM page_nodes WHERE url = ?", (url,)).fetchone()
        return dict(row) if row else None

    def update_page_node(self, url: str, **kwargs):
        sets = ", ".join(f"{k} = ?" for k in kwargs)
        vals = list(kwargs.values()) + [url]
        self._conn.execute(f"UPDATE page_nodes SET {sets}, updated_at = datetime('now') WHERE url = ?", vals)
        self._conn.commit()

    def list_all_pages(self) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM page_nodes").fetchall()
        return [dict(r) for r in rows]

    def add_navigation_edge(self, source_url: str, target_url: str, trigger_description: str = ""):
        from datetime import datetime
        self._conn.execute(
            "INSERT INTO navigation_edges (source_url, target_url, trigger_description, discovered_at) VALUES (?, ?, ?, ?)",
            (source_url, target_url, trigger_description, datetime.now().isoformat()),
        )
        self._conn.commit()

    def get_navigation_edges(self, source_url: str) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM navigation_edges WHERE source_url = ?", (source_url,)).fetchall()
        return [dict(r) for r in rows]

    def add_test_case(self, name: str, priority: str, source: str,
                      steps_json: str, exploration_path: str,
                      page_url: str = "") -> int:
        from datetime import datetime
        cur = self._conn.execute(
            "INSERT INTO test_cases (name, priority, source, page_url, steps_json, exploration_path, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name, priority, source, page_url, steps_json, exploration_path, datetime.now().isoformat()),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_test_cases_for_page(self, page_url: str) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM test_cases WHERE page_url = ?", (page_url,)).fetchall()
        return [dict(r) for r in rows]

    def add_bug(self, title: str, severity: str, page_url: str, description: str = "") -> int:
        from datetime import datetime
        cur = self._conn.execute(
            "INSERT INTO bugs (title, severity, page_url, description, discovered_at) VALUES (?, ?, ?, ?, ?)",
            (title, severity, page_url, description, datetime.now().isoformat()),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_bugs_for_page(self, page_url: str) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM bugs WHERE page_url = ?", (page_url,)).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        self._conn.close()
