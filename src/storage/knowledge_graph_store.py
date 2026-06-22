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
            CREATE TABLE IF NOT EXISTS interaction_cache (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                page_signature TEXT NOT NULL,
                action_desc TEXT NOT NULL,
                locator_hint TEXT,
                strategy TEXT,
                success INTEGER DEFAULT 0,
                hit_count INTEGER DEFAULT 1,
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(platform, page_signature, action_desc)
            );
            CREATE TABLE IF NOT EXISTS interaction_patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform TEXT NOT NULL,
                component_type TEXT NOT NULL,
                recommended_strategy TEXT,
                success_rate REAL DEFAULT 0.0,
                sample_count INTEGER DEFAULT 0,
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(platform, component_type)
            );
            CREATE TABLE IF NOT EXISTS explorations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target TEXT NOT NULL,
                platform TEXT NOT NULL,
                strategy TEXT DEFAULT 'broad',
                status TEXT DEFAULT 'pending',
                step_count INTEGER DEFAULT 0,
                pages_explored INTEGER DEFAULT 0,
                error_message TEXT,
                created_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS test_executions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id INTEGER,
                run_id TEXT,
                platform TEXT,
                adapter_target TEXT,
                status TEXT DEFAULT 'pending',
                step_count INTEGER DEFAULT 0,
                vl_call_count INTEGER DEFAULT 0,
                cache_hit_count INTEGER DEFAULT 0,
                vl_cost_estimated REAL DEFAULT 0.0,
                error_message TEXT,
                started_at TEXT,
                finished_at TEXT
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

    def update_interaction_cache(self, platform: str, page_signature: str,
                                  action_desc: str, locator_hint: str = "",
                                  strategy: str = "", success: bool = False):
        from datetime import datetime
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT INTO interaction_cache
               (platform, page_signature, action_desc, locator_hint, strategy, success, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(platform, page_signature, action_desc)
               DO UPDATE SET
                 locator_hint = excluded.locator_hint,
                 strategy = excluded.strategy,
                 success = excluded.success,
                 hit_count = hit_count + 1,
                 updated_at = excluded.updated_at""",
            (platform, page_signature, action_desc, locator_hint, strategy,
             int(success), now, now),
        )
        self._conn.commit()

    def get_cached_hint(self, platform: str, page_signature: str,
                        action_desc: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM interaction_cache WHERE platform = ? AND page_signature = ? AND action_desc = ?",
            (platform, page_signature, action_desc),
        ).fetchone()
        return dict(row) if row else None

    def update_interaction_pattern(self, platform: str, component_type: str,
                                    recommended_strategy: str = "",
                                    success_rate: float = 0.0):
        from datetime import datetime
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT INTO interaction_patterns
               (platform, component_type, recommended_strategy, success_rate, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(platform, component_type)
               DO UPDATE SET
                 recommended_strategy = excluded.recommended_strategy,
                 success_rate = excluded.success_rate,
                 sample_count = sample_count + 1,
                 updated_at = excluded.updated_at""",
            (platform, component_type, recommended_strategy, success_rate, now, now),
        )
        self._conn.commit()

    def get_pattern(self, platform: str, component_type: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM interaction_patterns WHERE platform = ? AND component_type = ?",
            (platform, component_type),
        ).fetchone()
        return dict(row) if row else None

    def create_execution(self, case_id: int, run_id: str = "",
                         platform: str = "", adapter_target: str = "") -> int:
        from datetime import datetime
        cur = self._conn.execute(
            """INSERT INTO test_executions
               (case_id, run_id, platform, adapter_target, started_at)
               VALUES (?, ?, ?, ?, ?)""",
            (case_id, run_id, platform, adapter_target, datetime.now().isoformat()),
        )
        self._conn.commit()
        return cur.lastrowid

    def update_execution(self, exec_id: int, **kwargs):
        from datetime import datetime
        kwargs["finished_at"] = datetime.now().isoformat()
        sets = ", ".join(f"{k} = ?" for k in kwargs)
        vals = list(kwargs.values()) + [exec_id]
        self._conn.execute(
            f"UPDATE test_executions SET {sets} WHERE id = ?", vals,
        )
        self._conn.commit()

    def get_execution(self, exec_id: int) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM test_executions WHERE id = ?", (exec_id,),
        ).fetchone()
        return dict(row) if row else None

    def create_exploration(self, target: str, platform: str,
                           strategy: str = "broad") -> int:
        from datetime import datetime
        now = datetime.now().isoformat()
        cur = self._conn.execute(
            """INSERT INTO explorations
               (target, platform, strategy, status, created_at, updated_at)
               VALUES (?, ?, ?, 'pending', ?, ?)""",
            (target, platform, strategy, now, now),
        )
        self._conn.commit()
        return cur.lastrowid

    def update_exploration_status(self, exp_id: int, status: str = None,
                                   step_count: int = None,
                                   pages_explored: int = None,
                                   error_message: str = None):
        from datetime import datetime
        kwargs = {"updated_at": datetime.now().isoformat()}
        if status is not None:
            kwargs["status"] = status
        if step_count is not None:
            kwargs["step_count"] = step_count
        if pages_explored is not None:
            kwargs["pages_explored"] = pages_explored
        if error_message is not None:
            kwargs["error_message"] = error_message
        sets = ", ".join(f"{k} = ?" for k in kwargs)
        vals = list(kwargs.values()) + [exp_id]
        self._conn.execute(
            f"UPDATE explorations SET {sets} WHERE id = ?", vals,
        )
        self._conn.commit()

    def get_exploration(self, exp_id: int) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM explorations WHERE id = ?", (exp_id,),
        ).fetchone()
        return dict(row) if row else None

    def list_explorations(self, status: str = None) -> list[dict]:
        if status:
            rows = self._conn.execute(
                "SELECT * FROM explorations WHERE status = ? ORDER BY id DESC",
                (status,),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM explorations ORDER BY id DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        self._conn.close()
