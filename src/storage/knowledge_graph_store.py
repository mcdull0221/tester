"""Knowledge Graph SQLite storage for exploratory testing."""
from __future__ import annotations
import random
import sqlite3
import string
from datetime import datetime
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
            CREATE TABLE IF NOT EXISTS exploration_paths (
                path_id TEXT PRIMARY KEY,
                root_url TEXT,
                target TEXT,
                strategy TEXT DEFAULT 'broad',
                status TEXT DEFAULT 'running',
                step_count INTEGER DEFAULT 0,
                pages_discovered INTEGER DEFAULT 0,
                pages_deep_explored INTEGER DEFAULT 0,
                cases_generated INTEGER DEFAULT 0,
                coverage_pct REAL DEFAULT 0.0,
                created_at TEXT,
                updated_at TEXT
            );
            CREATE TABLE IF NOT EXISTS exploration_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path_id TEXT,
                step_number INTEGER,
                from_url TEXT,
                to_url TEXT,
                from_page_type TEXT,
                to_page_type TEXT,
                action TEXT,
                element_text TEXT,
                element_type TEXT,
                success INTEGER DEFAULT 0,
                screenshot_path TEXT,
                timestamp TEXT
            );
            CREATE TABLE IF NOT EXISTS page_tree_nodes (
                url TEXT NOT NULL,
                page_type TEXT NOT NULL,
                title TEXT DEFAULT '',
                elements_json TEXT DEFAULT '[]',
                depth INTEGER DEFAULT 0,
                visited INTEGER DEFAULT 0,
                test_case_ids TEXT DEFAULT '',
                explored_at TEXT,
                updated_at TEXT,
                PRIMARY KEY (url, page_type)
            );
        """)
        self._migrate()

    def _migrate(self):
        """Add columns to existing tables if missing."""
        for col, typedef in [
            ("node_key", "TEXT"),
            ("elements_json", "TEXT"),
            ("visited", "INTEGER DEFAULT 0"),
            ("test_case_ids", "TEXT"),
            ("depth", "INTEGER DEFAULT 0"),
            ("platform", "TEXT DEFAULT 'web'"),
        ]:
            try:
                self._conn.execute(f"SELECT {col} FROM page_nodes LIMIT 1")
            except Exception:
                self._conn.execute(f"ALTER TABLE page_nodes ADD COLUMN {col} {typedef}")
        for col, typedef in [
            ("status", "TEXT DEFAULT 'pending'"),
            ("path_id", "TEXT"),
        ]:
            try:
                self._conn.execute(f"SELECT {col} FROM test_cases LIMIT 1")
            except Exception:
                self._conn.execute(f"ALTER TABLE test_cases ADD COLUMN {col} {typedef}")
        self._conn.commit()

    def add_page_node(self, url: str, title: str, page_type: str,
                      element_count: int = 0, depth_score: float = 0.0,
                      platform: str = "web"):
        from datetime import datetime
        now = datetime.now().isoformat()
        
        # Check if platform column exists, add if not
        try:
            self._conn.execute("SELECT platform FROM page_nodes LIMIT 1")
        except:
            self._conn.execute("ALTER TABLE page_nodes ADD COLUMN platform TEXT DEFAULT 'web'")
        
        self._conn.execute(
            "INSERT OR REPLACE INTO page_nodes (url, title, page_type, element_count, depth_score, platform, explored_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (url, title, page_type, element_count, depth_score, platform, now, now),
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

    def list_pages_by_platform(self, platform: str) -> list[dict]:
        """List pages filtered by platform."""
        try:
            rows = self._conn.execute(
                "SELECT * FROM page_nodes WHERE platform = ?", (platform,)
            ).fetchall()
            return [dict(r) for r in rows]
        except:
            # Fallback if platform column doesn't exist
            return self.list_all_pages()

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

    # ── Exploration Tree Methods ────────────────────────────

    def upsert_page_node(self, url: str, page_type: str, title: str = "",
                         elements_json: str = "", depth: int = 0):
        """Insert or update a page node with url+page_type composite key."""
        from datetime import datetime
        now = datetime.now().isoformat()
        node_key = f"{url}|{page_type}"
        self._conn.execute(
            """INSERT INTO page_nodes_v2 (node_key, url, page_type, title, elements_json, depth, visited, explored_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
               ON CONFLICT(node_key) DO UPDATE SET
                 title = excluded.title,
                 elements_json = excluded.elements_json,
                 depth = excluded.depth,
                 visited = 1,
                 updated_at = excluded.updated_at""",
            (node_key, url, page_type, title[:200], elements_json[:2000], depth, now, now),
        )
        self._conn.commit()

    def get_page_node_v2(self, url: str, page_type: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM page_nodes_v2 WHERE node_key = ?", (f"{url}|{page_type}",)
        ).fetchone()
        return dict(row) if row else None

    def list_page_tree(self) -> list[dict]:
        """Return all discovered pages as a flat list (for tree rendering)."""
        rows = self._conn.execute(
            "SELECT * FROM page_nodes_v2 ORDER BY depth"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_unvisited_pages(self) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM page_nodes_v2 WHERE visited = 0"
        ).fetchall()
        return [dict(r) for r in rows]

    def compute_coverage(self) -> dict:
        """Return coverage stats."""
        total = self._conn.execute("SELECT COUNT(*) FROM page_nodes_v2").fetchone()[0]
        visited = self._conn.execute("SELECT COUNT(*) FROM page_nodes_v2 WHERE visited = 1").fetchone()[0]
        return {
            "total": total,
            "visited": visited,
            "coverage_pct": (visited / total * 100) if total > 0 else 0,
        }

    def get_navigation_tree(self) -> list[dict]:
        """Return all navigation edges (for tree rendering)."""
        rows = self._conn.execute(
            "SELECT * FROM navigation_edges ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Exploration Path Methods ────────────────────────────

    def record_step(self, path_id: str, step_data: dict):
        """Record an exploration step."""
        from datetime import datetime
        self._conn.execute(
            """INSERT INTO exploration_steps
               (path_id, step_number, from_url, to_url, from_page_type, to_page_type,
                action, element_text, element_type, success, screenshot_path, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (path_id, step_data.get("step_number", 0),
             step_data.get("from_url", ""), step_data.get("to_url", ""),
             step_data.get("from_page_type", ""), step_data.get("to_page_type", ""),
             step_data.get("action", ""), step_data.get("element_text", ""),
             step_data.get("element_type", ""), step_data.get("success", 0),
             step_data.get("screenshot_path", ""), datetime.now().isoformat()),
        )
        self._conn.commit()

    def finish_path(self, path_id: str, stats: dict):
        """Finalize an exploration path."""
        from datetime import datetime
        now = datetime.now().isoformat()
        self._conn.execute(
            """UPDATE exploration_paths SET
               status = ?, step_count = ?, pages_discovered = ?,
               pages_deep_explored = ?, cases_generated = ?,
               coverage_pct = ?, updated_at = ?
               WHERE path_id = ?""",
            (stats.get("status", "completed"), stats.get("step_count", 0),
             stats.get("pages_discovered", 0), stats.get("pages_deep_explored", 0),
             stats.get("cases_generated", 0), stats.get("coverage_pct", 0),
             now, path_id),
        )
        self._conn.commit()

    def get_path_steps(self, path_id: str) -> list[dict]:
        """Return all steps for a path."""
        rows = self._conn.execute(
            "SELECT * FROM exploration_steps WHERE path_id = ? ORDER BY step_number",
            (path_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def list_paths(self) -> list[dict]:
        """List all exploration paths."""
        rows = self._conn.execute(
            "SELECT * FROM exploration_paths ORDER BY created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def close(self):
        self._conn.close()

    # ── Page tree (composite key: url + page_type) ─────────────────────

    def upsert_page_node(self, url: str, page_type: str, title: str = "",
                         elements_json: str = "[]", depth: int = 0,
                         test_case_ids: str = ""):
        now = datetime.now().isoformat()
        existing = self._conn.execute(
            "SELECT 1 FROM page_tree_nodes WHERE url = ? AND page_type = ?",
            (url, page_type),
        ).fetchone()
        if existing:
            self._conn.execute(
                """UPDATE page_tree_nodes
                   SET title = ?, elements_json = ?, depth = ?,
                       visited = 1, test_case_ids = ?, updated_at = ?
                   WHERE url = ? AND page_type = ?""",
                (title, elements_json, depth, test_case_ids, now, url, page_type),
            )
        else:
            self._conn.execute(
                """INSERT INTO page_tree_nodes
                   (url, page_type, title, elements_json, depth, test_case_ids,
                    visited, explored_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)""",
                (url, page_type, title, elements_json, depth, test_case_ids,
                 now, now),
            )
        self._conn.commit()

    def get_page_node_by_url_type(self, url: str, page_type: str) -> Optional[dict]:
        row = self._conn.execute(
            "SELECT * FROM page_tree_nodes WHERE url = ? AND page_type = ?",
            (url, page_type),
        ).fetchone()
        return dict(row) if row else None

    def list_all_page_nodes_v2(self) -> list[dict]:
        rows = self._conn.execute("SELECT * FROM page_tree_nodes").fetchall()
        return [dict(r) for r in rows]

    def mark_page_visited(self, url: str, page_type: str):
        now = datetime.now().isoformat()
        self._conn.execute(
            "UPDATE page_tree_nodes SET visited = 1, updated_at = ? WHERE url = ? AND page_type = ?",
            (now, url, page_type),
        )
        self._conn.commit()

    def add_elements_to_page(self, url: str, page_type: str, elements_json: str):
        now = datetime.now().isoformat()
        self._conn.execute(
            "UPDATE page_tree_nodes SET elements_json = ?, updated_at = ? WHERE url = ? AND page_type = ?",
            (elements_json, now, url, page_type),
        )
        self._conn.commit()

    def list_page_tree(self, root_url: str) -> dict:
        """Return all nodes and edges reachable from root_url as a tree dict."""
        nodes = self._conn.execute(
            "SELECT * FROM page_tree_nodes"
        ).fetchall()
        node_list = [dict(r) for r in nodes]

        all_edges = self._conn.execute(
            "SELECT * FROM navigation_edges"
        ).fetchall()
        edge_list = [dict(r) for r in all_edges]

        paths = self._conn.execute(
            "SELECT * FROM exploration_paths WHERE root_url = ?", (root_url,)
        ).fetchall()
        path_list = [dict(p) for p in paths]

        path_ids = [p["path_id"] for p in path_list]
        step_list = []
        for pid in path_ids:
            steps = self._conn.execute(
                "SELECT * FROM exploration_steps WHERE path_id = ? ORDER BY step_number",
                (pid,),
            ).fetchall()
            step_list.extend([dict(s) for s in steps])

        return {
            "root_url": root_url,
            "nodes": node_list,
            "edges": edge_list,
            "paths": path_list,
            "steps": step_list,
        }

    def get_unvisited_pages(self, root_url: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM page_tree_nodes WHERE visited = 0"
        ).fetchall()
        return [dict(r) for r in rows]

    def get_tree_stats(self, root_url: str) -> dict:
        total = self._conn.execute(
            "SELECT COUNT(*) FROM page_tree_nodes"
        ).fetchone()[0]
        explored = self._conn.execute(
            "SELECT COUNT(*) FROM page_tree_nodes WHERE visited = 1"
        ).fetchone()[0]
        coverage = (explored / total * 100) if total else 0.0
        return {
            "total": total,
            "discovered": total,
            "explored": explored,
            "coverage_pct": round(coverage, 2),
        }

    # ── Exploration path management ────────────────────────────────────

    @staticmethod
    def _generate_path_id() -> str:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        rand = "".join(random.choices(string.digits, k=4))
        return f"path_{ts}_{rand}"

    def create_exploration_path(self, root_url: str, target: str,
                                strategy: str = "broad") -> str:
        path_id = self._generate_path_id()
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT INTO exploration_paths
               (path_id, root_url, target, strategy, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, 'running', ?, ?)""",
            (path_id, root_url, target, strategy, now, now),
        )
        self._conn.commit()
        return path_id

    def record_step(self, path_id: str, step_data: dict):
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT INTO exploration_steps
               (path_id, step_number, from_url, to_url, from_page_type, to_page_type,
                action, element_text, element_type, success, screenshot_path, timestamp)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                path_id,
                step_data.get("step_number", 0),
                step_data.get("from_url", ""),
                step_data.get("to_url", ""),
                step_data.get("from_page_type", ""),
                step_data.get("to_page_type", ""),
                step_data.get("action", ""),
                step_data.get("element_text", ""),
                step_data.get("element_type", ""),
                int(step_data.get("success", 0)),
                step_data.get("screenshot_path", ""),
                now,
            ),
        )
        self._conn.commit()

    def finish_path(self, path_id: str, stats: dict):
        now = datetime.now().isoformat()
        self._conn.execute(
            """UPDATE exploration_paths
               SET status = 'finished',
                   step_count = ?, pages_discovered = ?,
                   pages_deep_explored = ?, cases_generated = ?,
                   coverage_pct = ?, updated_at = ?
               WHERE path_id = ?""",
            (
                stats.get("step_count", 0),
                stats.get("pages_discovered", 0),
                stats.get("pages_deep_explored", 0),
                stats.get("cases_generated", 0),
                stats.get("coverage_pct", 0.0),
                now,
                path_id,
            ),
        )
        self._conn.commit()

    def get_path_steps(self, path_id: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM exploration_steps WHERE path_id = ? ORDER BY step_number",
            (path_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_path_tree(self, root_url: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM exploration_paths WHERE root_url = ? ORDER BY created_at",
            (root_url,),
        ).fetchall()
        result = []
        for row in rows:
            p = dict(row)
            p["steps"] = self.get_path_steps(p["path_id"])
            result.append(p)
        return result

    # ── Test case generation tracking ──────────────────────────────────

    def add_test_case_v2(self, name: str, priority: str, source: str,
                         steps_json: str, exploration_path: str = "",
                         page_url: str = "", status: str = "pending",
                         path_id: str = "") -> int:
        now = datetime.now().isoformat()
        cur = self._conn.execute(
            """INSERT INTO test_cases
               (name, priority, source, page_url, steps_json, exploration_path,
                status, path_id, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, priority, source, page_url, steps_json, exploration_path,
             status, path_id, now),
        )
        self._conn.commit()
        return cur.lastrowid

    def update_test_case_status(self, case_id: int, status: str):
        self._conn.execute(
            "UPDATE test_cases SET status = ? WHERE id = ?",
            (status, case_id),
        )
        self._conn.commit()

    def list_test_cases_by_status(self, status: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM test_cases WHERE status = ? ORDER BY id",
            (status,),
        ).fetchall()
        return [dict(r) for r in rows]

    def get_test_case_stats(self, path_id: str) -> dict:
        rows = self._conn.execute(
            "SELECT status, COUNT(*) as cnt FROM test_cases WHERE path_id = ? GROUP BY status",
            (path_id,),
        ).fetchall()
        stats = {r["status"]: r["cnt"] for r in rows}
        stats["total"] = sum(stats.values())
        return stats

    # ── Coverage computation ───────────────────────────────────────────

    def compute_coverage(self, root_url: str) -> float:
        discovered = self._conn.execute(
            "SELECT COUNT(*) FROM page_tree_nodes"
        ).fetchone()[0]
        if discovered == 0:
            return 0.0
        explored = self._conn.execute(
            "SELECT COUNT(*) FROM page_tree_nodes WHERE visited = 1"
        ).fetchone()[0]
        return round(explored / discovered * 100, 2)
