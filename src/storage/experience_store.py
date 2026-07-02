"""ExperienceStore — 经验存储层（规则/缺陷模式/经验摘要/指标）。"""
from __future__ import annotations
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional


class ExperienceStore:
    """SQLite storage for exploration experience data."""

    def __init__(self, db_path: str = "data/experience.db"):
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._create_tables()

    def _create_tables(self):
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS exploration_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_type TEXT NOT NULL,
                page_pattern TEXT NOT NULL,
                platform TEXT DEFAULT 'web',
                description TEXT NOT NULL,
                action_sequence TEXT NOT NULL DEFAULT '[]',
                source_paths TEXT DEFAULT '',
                keywords TEXT DEFAULT '',
                hit_count INTEGER DEFAULT 0,
                success_rate REAL DEFAULT 0.0,
                embedding BLOB,
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(rule_type, page_pattern, platform)
            );
            CREATE TABLE IF NOT EXISTS defect_patterns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pattern_name TEXT NOT NULL,
                symptom TEXT NOT NULL,
                trigger_condition TEXT NOT NULL,
                severity TEXT DEFAULT 'P2',
                occurrence_count INTEGER DEFAULT 1,
                sample_urls TEXT DEFAULT '',
                created_at TEXT,
                updated_at TEXT,
                UNIQUE(pattern_name)
            );
            CREATE TABLE IF NOT EXISTS experience_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                path_id TEXT NOT NULL,
                summary TEXT NOT NULL,
                success_paths TEXT DEFAULT '[]',
                failure_patterns TEXT DEFAULT '[]',
                lessons_learned TEXT DEFAULT '[]',
                quality_score REAL DEFAULT 0.0,
                created_at TEXT,
                UNIQUE(path_id)
            );
            CREATE TABLE IF NOT EXISTS smartness_metrics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                metric_date TEXT NOT NULL,
                metric_type TEXT NOT NULL,
                metric_value REAL NOT NULL,
                context TEXT DEFAULT '',
                created_at TEXT,
                UNIQUE(metric_date, metric_type, context)
            );
        """)
        self._conn.commit()
        self._migrate()

    def _migrate(self):
        """Add columns to existing tables if missing."""
        for col, typedef in [
            ("keywords", "TEXT DEFAULT ''"),
            ("embedding", "BLOB"),
            ("platform", "TEXT DEFAULT 'web'"),
        ]:
            try:
                self._conn.execute(f"SELECT {col} FROM exploration_rules LIMIT 1")
            except Exception:
                self._conn.execute(f"ALTER TABLE exploration_rules ADD COLUMN {col} {typedef}")
        self._conn.commit()

    # ── Rules ────────────────────────────────────────────────

    def save_rule(self, rule_type: str, page_pattern: str, description: str,
                  action_sequence: str = "[]", source_paths: str = "",
                  keywords: str = "", platform: str = "web") -> int:
        now = datetime.now().isoformat()
        cur = self._conn.execute(
            """INSERT OR REPLACE INTO exploration_rules
               (rule_type, page_pattern, platform, description, action_sequence,
                source_paths, keywords, hit_count, success_rate, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, 0, 0.0, ?, ?)""",
            (rule_type, page_pattern, platform, description, action_sequence,
             source_paths, keywords, now, now),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_rules_for_page(self, page_type: str, platform: str = "web",
                           limit: int = 5) -> list[dict]:
        rows = self._conn.execute(
            """SELECT * FROM exploration_rules
               WHERE (page_pattern = ? OR page_pattern LIKE ?) AND platform = ?
               ORDER BY hit_count DESC, success_rate DESC
               LIMIT ?""",
            (page_type, f"%{page_type}%", platform, limit),
        ).fetchall()
        return [dict(r) for r in rows]

    def search_rules(self, query: str, limit: int = 5, platform: str = "web") -> list[dict]:
        """BM25-style text search on rule descriptions and keywords.

        Matches query tokens against description, keywords, and page_pattern.
        OR logic: any token match counts; more matches = higher rank.
        Filters by platform.
        """
        if not query.strip():
            return []

        import re
        tokens = re.split(r'[\s,，、；;]+', query.strip())
        tokens = [t for t in tokens if len(t) >= 1]
        if not tokens:
            return []

        # OR logic: any token matching is enough
        or_conditions = []
        params = []
        for token in tokens:
            or_conditions.append(
                "(description LIKE ? OR keywords LIKE ? OR page_pattern LIKE ?)"
            )
            params.extend([f"%{token}%", f"%{token}%", f"%{token}%"])

        where_clause = " OR ".join(or_conditions)

        # Score: count matching tokens (more matches = higher relevance)
        score_parts = []
        for token in tokens:
            score_parts.append(
                f"(CASE WHEN description LIKE ? THEN 2 ELSE 0 END + "
                f"CASE WHEN keywords LIKE ? THEN 3 ELSE 0 END + "
                f"CASE WHEN page_pattern LIKE ? THEN 1 ELSE 0 END)"
            )
            params.extend([f"%{token}%", f"%{token}%", f"%{token}%"])

        score_expr = " + ".join(score_parts)
        params.extend([platform, limit])

        rows = self._conn.execute(
            f"""SELECT *, ({score_expr}) as relevance
                FROM exploration_rules
                WHERE ({where_clause}) AND platform = ?
                ORDER BY relevance DESC, success_rate DESC, hit_count DESC
                LIMIT ?""",
            params,
        ).fetchall()
        return [dict(r) for r in rows]

    def search_rules_semantic(self, query: str, limit: int = 5, platform: str = "web") -> list[dict]:
        """Semantic search using character n-gram similarity.

        Fetches all rules for the given platform, computes similarity with query, returns top matches.
        Falls back to BM25 if no results from similarity.
        """
        from src.core.explorer.rule_engine import semantic_similarity

        # Get rules for this platform only
        all_rules = self._conn.execute(
            "SELECT * FROM exploration_rules WHERE platform = ? ORDER BY hit_count DESC LIMIT 100",
            (platform,),
        ).fetchall()
        all_rules = [dict(r) for r in all_rules]

        if not all_rules:
            return []

        # Compute semantic similarity for each rule
        scored = []
        for r in all_rules:
            desc = r.get("description", "")
            keywords = r.get("keywords", "")
            page_pattern = r.get("page_pattern", "")

            # Combine all text fields for similarity
            rule_text = f"{desc} {keywords} {page_pattern}"
            sim = semantic_similarity(query, rule_text)
            if sim > 0.05:  # Minimum threshold
                r["_semantic_score"] = sim
                scored.append(r)

        # Sort by semantic score + success_rate
        scored.sort(key=lambda x: (x["_semantic_score"], x.get("success_rate", 0)), reverse=True)

        # If no semantic matches, fall back to BM25
        if not scored:
            return self.search_rules(query, limit=limit)

        return scored[:limit]

    def increment_rule_hit(self, page_pattern: str):
        self._conn.execute(
            """UPDATE exploration_rules SET hit_count = hit_count + 1,
               updated_at = ? WHERE page_pattern = ?""",
            (datetime.now().isoformat(), page_pattern),
        )
        self._conn.commit()

    def update_rule_success_rate(self, rule_id: int, success_rate: float):
        self._conn.execute(
            "UPDATE exploration_rules SET success_rate = ?, updated_at = ? WHERE id = ?",
            (success_rate, datetime.now().isoformat(), rule_id),
        )
        self._conn.commit()

    # ── Defect Patterns ──────────────────────────────────────

    def save_defect_pattern(self, pattern_name: str, symptom: str,
                            trigger_condition: str, severity: str = "P2",
                            sample_urls: str = "") -> int:
        now = datetime.now().isoformat()
        cur = self._conn.execute(
            """INSERT OR REPLACE INTO defect_patterns
               (pattern_name, symptom, trigger_condition, severity,
                occurrence_count, sample_urls, created_at, updated_at)
               VALUES (?, ?, ?, ?, 1, ?, ?, ?)""",
            (pattern_name, symptom, trigger_condition, severity,
             sample_urls, now, now),
        )
        self._conn.commit()
        return cur.lastrowid

    def get_defect_patterns_for_page(self, page_type: str) -> list[dict]:
        rows = self._conn.execute(
            "SELECT * FROM defect_patterns WHERE trigger_condition LIKE ? ORDER BY occurrence_count DESC",
            (f"%{page_type}%",),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Experience Summaries ─────────────────────────────────

    def save_experience_summary(self, path_id: str, summary: str,
                                success_paths: str = "[]",
                                failure_patterns: str = "[]",
                                lessons_learned: str = "[]",
                                quality_score: float = 0.0) -> int:
        now = datetime.now().isoformat()
        cur = self._conn.execute(
            """INSERT OR REPLACE INTO experience_summaries
               (path_id, summary, success_paths, failure_patterns,
                lessons_learned, quality_score, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (path_id, summary, success_paths, failure_patterns,
             lessons_learned, quality_score, now),
        )
        self._conn.commit()
        return cur.lastrowid

    # ── Metrics ──────────────────────────────────────────────

    def save_metric(self, metric_date: str, metric_type: str,
                    metric_value: float, context: str = ""):
        now = datetime.now().isoformat()
        self._conn.execute(
            """INSERT OR REPLACE INTO smartness_metrics
               (metric_date, metric_type, metric_value, context, created_at)
               VALUES (?, ?, ?, ?, ?)""",
            (metric_date, metric_type, metric_value, context, now),
        )
        self._conn.commit()

    def get_metric_trend(self, metric_type: str, days: int = 30,
                         context: str = "") -> list[dict]:
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        if context:
            rows = self._conn.execute(
                """SELECT * FROM smartness_metrics
                   WHERE metric_type = ? AND context = ? AND metric_date >= ?
                   ORDER BY metric_date""",
                (metric_type, context, cutoff),
            ).fetchall()
        else:
            rows = self._conn.execute(
                """SELECT * FROM smartness_metrics
                   WHERE metric_type = ? AND metric_date >= ?
                   ORDER BY metric_date""",
                (metric_type, cutoff),
            ).fetchall()
        return [dict(r) for r in rows]

    # ── Decay & Cleanup ─────────────────────────────────────

    def decay_and_cleanup(self, decay_days: int = 30, min_hit_count: int = 2,
                          remove_days: int = 90) -> dict:
        """Apply time-based decay and remove stale rules.

        - Rules not hit in `decay_days` get success_rate reduced by 10%
        - Rules with hit_count < min_hit_count and older than remove_days are deleted
        - Experience summaries older than remove_days are deleted
        - Metrics older than remove_days are deleted

        Returns cleanup stats.
        """
        now = datetime.now()
        stats = {"decayed": 0, "removed_rules": 0, "removed_summaries": 0, "removed_metrics": 0}

        # Decay: reduce success_rate for unused rules
        decay_cutoff = (now - timedelta(days=decay_days)).isoformat()
        self._conn.execute(
            """UPDATE exploration_rules
               SET success_rate = MAX(success_rate * 0.9, 0.0),
                   updated_at = ?
               WHERE updated_at < ? AND hit_count > 0""",
            (now.isoformat(), decay_cutoff),
        )
        stats["decayed"] = self._conn.total_changes

        # Remove stale rules
        remove_cutoff = (now - timedelta(days=remove_days)).isoformat()
        cur = self._conn.execute(
            """DELETE FROM exploration_rules
               WHERE (hit_count < ? AND created_at < ?) OR updated_at < ?""",
            (min_hit_count, remove_cutoff, remove_cutoff),
        )
        stats["removed_rules"] = cur.rowcount

        # Remove old summaries
        cur = self._conn.execute(
            "DELETE FROM experience_summaries WHERE created_at < ?",
            (remove_cutoff,),
        )
        stats["removed_summaries"] = cur.rowcount

        # Remove old metrics (by metric_date, not created_at)
        metric_cutoff = (now - timedelta(days=remove_days)).strftime("%Y-%m-%d")
        cur = self._conn.execute(
            "DELETE FROM smartness_metrics WHERE metric_date < ?",
            (metric_cutoff,),
        )
        stats["removed_metrics"] = cur.rowcount

        self._conn.commit()
        return stats

    def get_stats(self) -> dict:
        """Return counts of all experience data."""
        rules = self._conn.execute("SELECT COUNT(*) FROM exploration_rules").fetchone()[0]
        patterns = self._conn.execute("SELECT COUNT(*) FROM defect_patterns").fetchone()[0]
        summaries = self._conn.execute("SELECT COUNT(*) FROM experience_summaries").fetchone()[0]
        metrics = self._conn.execute("SELECT COUNT(*) FROM smartness_metrics").fetchone()[0]
        return {
            "rules": rules,
            "defect_patterns": patterns,
            "summaries": summaries,
            "metrics": metrics,
        }

    # ── Import / Export ─────────────────────────────────────

    def export_rules(self, filepath: str) -> int:
        """Export all rules to a JSON file. Returns count exported."""
        import json
        rows = self._conn.execute(
            "SELECT * FROM exploration_rules ORDER BY id"
        ).fetchall()
        rules = [dict(r) for r in rows]
        # Remove internal fields for portability
        for r in rules:
            r.pop("embedding", None)
            r.pop("id", None)
        Path(filepath).write_text(
            json.dumps(rules, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return len(rules)

    def import_rules(self, filepath: str) -> dict:
        """Import rules from a JSON file. Returns import stats."""
        import json
        content = Path(filepath).read_text(encoding="utf-8")
        rules = json.loads(content)
        imported = 0
        skipped = 0
        for r in rules:
            try:
                self.save_rule(
                    rule_type=r.get("rule_type", "imported"),
                    page_pattern=r.get("page_pattern", ""),
                    description=r.get("description", ""),
                    action_sequence=r.get("action_sequence", "[]"),
                    source_paths=r.get("source_paths", "imported"),
                    keywords=r.get("keywords", ""),
                )
                imported += 1
            except Exception:
                skipped += 1
        return {"imported": imported, "skipped": skipped}

    def export_defect_patterns(self, filepath: str) -> int:
        """Export defect patterns to JSON. Returns count."""
        import json
        rows = self._conn.execute(
            "SELECT * FROM defect_patterns ORDER BY id"
        ).fetchall()
        patterns = [dict(r) for r in rows]
        for p in patterns:
            p.pop("id", None)
        Path(filepath).write_text(
            json.dumps(patterns, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return len(patterns)

    def close(self):
        self._conn.close()
