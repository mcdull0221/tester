"""Phase 0 - Page Object Knowledge Base (POKB)

Stores page element → selector mappings. Core execution dependency.
Execution reads from POKB (zero LLM); only self-healing triggers LLM.

Storage: SQLite (local, zero-config)
"""
import sqlite3
import json
from datetime import datetime, timezone
from loguru import logger
from pathlib import Path
from typing import Optional

from src.storage.migration import SchemaMigration


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS page_objects (
    po_id         TEXT PRIMARY KEY,
    page_url      TEXT NOT NULL,
    page_name     TEXT NOT NULL,
    element_name  TEXT NOT NULL,
    element_type  TEXT NOT NULL,
    primary_selector TEXT NOT NULL,
    fallback_selectors TEXT DEFAULT '[]',
    locator_strategy TEXT DEFAULT 'name > aria-label > placeholder > text',
    bound_case_ids   TEXT DEFAULT '[]',
    last_validated_at TEXT,
    validation_count INTEGER DEFAULT 0,
    heal_count     INTEGER DEFAULT 0,
    source         TEXT DEFAULT 'manual',
    snapshot_anchor TEXT,
    remark         TEXT
);

CREATE INDEX IF NOT EXISTS idx_pokb_url_element
    ON page_objects(page_url, element_name);
"""


class PageObjectKB(SchemaMigration):
    """Page Object Knowledge Base — the spine of the execution engine."""

    _migrations = [
        (1, "baseline: page_objects table", ""),
        (2, "add created_at column", "ALTER TABLE page_objects ADD COLUMN created_at TEXT DEFAULT '';"),
        (3, "add is_active column", "ALTER TABLE page_objects ADD COLUMN is_active TEXT DEFAULT 'true';"),
        (4, "add region + bbox + parent_chain",
         "ALTER TABLE page_objects ADD COLUMN page_region TEXT DEFAULT 'main';"
         "ALTER TABLE page_objects ADD COLUMN bounding_box TEXT DEFAULT '{}';"
         "ALTER TABLE page_objects ADD COLUMN parent_chain TEXT DEFAULT '[]';"),
    ]

    def __init__(self, db_path: str = "data/pokb.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(CREATE_TABLE_SQL)
        self._conn.commit()
        self._apply_migrations()

    # ── CRUD ──────────────────────────────────────────────

    def insert(self, *, page_url: str, page_name: str,
               element_name: str, element_type: str,
               primary_selector: str,
               fallback_selectors: Optional[list[str]] = None,
               locator_strategy: str = "",
               bound_case_ids: Optional[list[str]] = None,
               source: str = "manual",
               snapshot_anchor: Optional[str] = None,
               remark: Optional[str] = None) -> str:
        """Insert a new page object. Returns po_id."""
        import uuid
        po_id = f"PO-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid.uuid4().hex[:6]}"

        self._conn.execute("""
            INSERT INTO page_objects
                (po_id, page_url, page_name, element_name, element_type,
                 primary_selector, fallback_selectors, locator_strategy,
                 bound_case_ids, source, snapshot_anchor, remark)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            po_id, page_url, page_name, element_name, element_type,
            self._normalize_selector_text(primary_selector),
            json.dumps(fallback_selectors or [], ensure_ascii=False),
            locator_strategy,
            json.dumps(bound_case_ids or [], ensure_ascii=False),
            source, snapshot_anchor, remark
        ))
        self._conn.commit()
        return po_id

    def get_selector(self, page_url: str, element_name: str,
                     region: str = "") -> Optional[dict]:
        """Get selector scheme for a page element. Returns None if not found.

        Uses a multi-tier matching strategy:
          1. Exact match on (page_url, element_name)
          2. Substring match: element_name is substring of stored name (or vice versa)
          3. Cleaned match: strip common suffixes and prefixes, try again

        When region is specified (e.g. 'main', 'sidebar'), prefer entries whose
        page_region matches, to avoid sidebar/main-content name collisions.
        """
        row = self._conn.execute("""
            SELECT * FROM page_objects
            WHERE page_url = ? AND element_name = ?
              AND (is_active = 'true' OR is_active IS NULL)
            LIMIT 1
        """, (page_url, element_name)).fetchone()

        if row:
            return self._row_to_scheme(row)

        # ── Tier 2: substring fuzzy match ──
        # Fetch all elements for this page and search in Python
        candidates = self._conn.execute("""
            SELECT * FROM page_objects
            WHERE page_url = ?
              AND (is_active = 'true' OR is_active IS NULL)
        """, (page_url,)).fetchall()

        def _prefer_region(matches: list) -> Optional[dict]:
            """From matching rows, prefer the one whose page_region matches."""
            if not matches:
                return None
            if region:
                for m in matches:
                    r = m['page_region'] if 'page_region' in m.keys() else 'main'
                    if r == region:
                        return self._row_to_scheme(m)
            return self._row_to_scheme(matches[0])

        # Collect all substring matches
        substring_matches = []
        for cand in candidates:
            stored = cand['element_name']
            if stored in element_name or element_name in stored:
                substring_matches.append(cand)

        if substring_matches:
            result = _prefer_region(substring_matches)
            if result:
                logger.debug(
                    f"[POKB] Substring match: '{element_name}' "
                    f"(region={region or 'any'})"
                )
                return result

        # ── Tier 3: cleaned match (strip quotes, suffixes, prefixes) ──
        clean_query = self._clean_element_name(element_name)
        if clean_query and clean_query != element_name:
            cleaned_matches = []
            for cand in candidates:
                stored = cand['element_name']
                clean_stored = self._clean_element_name(stored)
                if clean_stored and clean_stored == clean_query:
                    cleaned_matches.append(cand)

            if cleaned_matches:
                result = _prefer_region(cleaned_matches)
                if result:
                    logger.debug(
                        f"[POKB] Cleaned match: '{element_name}' -> '{clean_query}' "
                        f"(region={region or 'any'})"
                    )
                    return result

        return None

    @staticmethod
    def _clean_element_name(name: str) -> str:
        """Strip quotes, common suffixes/prefixes for fuzzy matching.

        All quote characters (ASCII double/single, CJK corner brackets, etc.)
        are REMOVED from anywhere in the string, not just the ends.  This
        handles inputs like '"新增网点"按钮' where quotes appear mid-string.

        Examples:
          '"新增网点"按钮' → '新增网点'
          '+ 新增网点'      → '新增网点'
          '新增网点按钮'     → '新增网点'
        """
        import re
        cleaned = name.strip()
        # Remove ALL quote chars from anywhere (strip() only does ends)
        cleaned = re.sub(r'[\"\'""''「」『』]', '', cleaned)
        # Strip leading markers (+ , *, -, etc.)
        cleaned = re.sub(r'^[+\-·\s]+', '', cleaned).strip()
        # Strip trailing type suffixes
        for suffix in ['按钮', '输入框', '下拉框', '搜索框', '链接', '图标',
                       '复选框', '单选框', '文本框', '选择框', '菜单']:
            if cleaned.endswith(suffix):
                cleaned = cleaned[:-len(suffix)]
                break
        return cleaned.strip()

    def _row_to_scheme(self, row) -> dict:
        """Convert a DB row to a selector scheme dict."""
        return {
            'po_id': row['po_id'],
            'element_name': row['element_name'],
            'element_type': row['element_type'],
            'primary_selector': row['primary_selector'],
            'fallback_selectors': json.loads(row['fallback_selectors']),
            'locator_strategy': row['locator_strategy'],
            'snapshot_anchor': row['snapshot_anchor'],
            'heal_count': row['heal_count'],
            'validation_count': row['validation_count'],
            'page_region': row['page_region'] if 'page_region' in row.keys() else 'main',
            'bounding_box': json.loads(row['bounding_box']) if 'bounding_box' in row.keys() and row['bounding_box'] else {},
            'parent_chain': json.loads(row['parent_chain']) if 'parent_chain' in row.keys() and row['parent_chain'] else [],
        }

    def get_by_case(self, case_id: str) -> list[dict]:
        """Get all page objects bound to a test case."""
        rows = self._conn.execute("""
            SELECT * FROM page_objects
            WHERE bound_case_ids LIKE ?
        """, (f'%"{case_id}"%',)).fetchall()

        results = []
        for row in rows:
            results.append({
                'po_id': row['po_id'],
                'page_url': row['page_url'],
                'page_name': row['page_name'],
                'element_name': row['element_name'],
                'element_type': row['element_type'],
                'primary_selector': row['primary_selector'],
                'fallback_selectors': json.loads(row['fallback_selectors']),
                'snapshot_anchor': row['snapshot_anchor'],
                'heal_count': row['heal_count'],
            })
        return results

    def update_selector(self, po_id: str, *,
                        new_primary: str = None,
                        new_fallbacks: list[str] = None,
                        heal_source: bool = False,
                        new_snapshot: str = None):
        """Update selector after self-healing or manual fix."""
        updates = []
        params = []

        if new_primary:
            updates.append("primary_selector = ?")
            params.append(self._normalize_selector_text(new_primary))
        if new_fallbacks is not None:
            updates.append("fallback_selectors = ?")
            params.append(json.dumps(new_fallbacks, ensure_ascii=False))
        if heal_source:
            updates.append("heal_count = heal_count + 1")
            updates.append("source = 'self_heal'")
        if new_snapshot:
            updates.append("snapshot_anchor = ?")
            params.append(new_snapshot)

        updates.append("last_validated_at = ?")
        params.append(datetime.now(timezone.utc).isoformat())

        params.append(po_id)
        self._conn.execute(
            f"UPDATE page_objects SET {', '.join(updates)} WHERE po_id = ?",
            params
        )
        self._conn.commit()

    def mark_validated(self, po_id: str):
        """Mark a page object as successfully validated (execution passed)."""
        self._conn.execute("""
            UPDATE page_objects
            SET last_validated_at = ?, validation_count = validation_count + 1
            WHERE po_id = ?
        """, (datetime.now(timezone.utc).isoformat(), po_id))
        self._conn.commit()

    def mark_validated_batch(self, page_url: str, element_names: list[str]):
        """Batch update validation timestamps for elements on a page.

        Used by VisionCrawler.refresh_expired() after re-crawling a page.
        """
        if not element_names:
            return
        now = datetime.now(timezone.utc).isoformat()
        with self._conn:
            for name in element_names:
                self._conn.execute(
                    "UPDATE page_objects "
                    "SET last_validated_at = ?, validation_count = validation_count + 1 "
                    "WHERE page_url = ? AND element_name = ? "
                    "AND (is_active = 'true' OR is_active IS NULL)",
                    (now, page_url, name),
                )
        logger.debug(
            f"[POKB] Batch validated {len(element_names)} elements on {page_url}"
        )

    # ── Enhanced Operations ─────────────────────────────────

    @staticmethod
    def _normalize_selector_text(selector: str) -> str:
        """Clean up icon-prefixed text in :has-text() / text() selectors.

        Vue/Ant Design components often render icon characters (anticon-plus,
        anticon-edit, etc.) as SVG before button text. The crawler captures
        these as literal "+ " or "* " prefixes in text content, producing
        selectors like ``button:has-text("+ 新增网点")`` that won't match
        because the "+" comes from an SVG icon, not text.

        Examples:
            'button:has-text("+ 新增网点")' → 'button:has-text("新增网点")'
            'a:has-text("* 编辑")'           → 'a:has-text("编辑")'
            'text("→ 下一步")'               → 'text("下一步")'
        """
        import re

        def _clean_text(match):
            full = match.group(0)  # e.g. ':has-text("+ 新增网点")'
            text = match.group(1)  # e.g. '+ 新增网点'
            # Determine the prefix used: ':has-text' or 'text'
            if full.startswith(':has-text'):
                prefix = ':has-text'
            else:
                prefix = 'text'
            # Strip leading icon markers (+, -, *, bullet, arrow, etc.)
            cleaned = re.sub(r'^[\+\-\*\•\→\›\»\>\s]+', '', text).strip()
            return f'{prefix}("{cleaned}")'

        return re.sub(
            r'(?::has-text|text)\s*\(\s*"([^"]*)"\s*\)',
            _clean_text,
            selector,
        )

    def batch_insert(self, entries: list[dict]) -> list[str]:
        """Insert multiple POKB entries in a single transaction.

        Args:
            entries: list of dicts with keys matching insert() kwargs

        Returns:
            list of generated po_ids
        """
        po_ids = []
        with self._conn:
            for entry in entries:
                po_id = self.insert(**entry)
                po_ids.append(po_id)
        logger.info(f"批量绑定完成: {len(po_ids)} 个页面对象")
        return po_ids

    def deactivate(self, po_id: str) -> bool:
        """Mark a POKB entry as inactive (not used for execution)."""
        result = self._conn.execute(
            "UPDATE page_objects SET is_active = 'false' WHERE po_id = ?",
            (po_id,)
        )
        self._conn.commit()
        if result.rowcount > 0:
            logger.info(f"POKB 条目已停用: {po_id}")
            return True
        return False

    def reactivate(self, po_id: str) -> bool:
        """Re-activate a previously deactivated entry."""
        result = self._conn.execute(
            "UPDATE page_objects SET is_active = 'true' WHERE po_id = ?",
            (po_id,)
        )
        self._conn.commit()
        if result.rowcount > 0:
            logger.info(f"POKB 条目已重新激活: {po_id}")
            return True
        return False

    def get_expired(self, days: int = 7) -> list[dict]:
        """Get POKB entries that haven't been validated in N days.

        Returns entries where last_validated_at IS NULL
        OR last_validated_at < (now - days).
        Only returns active ('true' or NULL) entries.
        """
        from datetime import timedelta
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

        rows = self._conn.execute("""
            SELECT * FROM page_objects
            WHERE (is_active = 'true' OR is_active IS NULL)
              AND (last_validated_at IS NULL OR last_validated_at < ?)
            ORDER BY last_validated_at ASC NULLS FIRST
        """, (cutoff,)).fetchall()

        return [dict(r) for r in rows]

    def get_health_summary(self) -> dict:
        """Get POKB health summary: totals, expired, heal rate, etc."""
        total = self._conn.execute(
            "SELECT COUNT(*) as cnt FROM page_objects"
        ).fetchone()['cnt']

        active = self._conn.execute(
            "SELECT COUNT(*) as cnt FROM page_objects "
            "WHERE is_active = 'true' OR is_active IS NULL"
        ).fetchone()['cnt']

        expired = len(self.get_expired(days=7))

        never_validated = self._conn.execute(
            "SELECT COUNT(*) as cnt FROM page_objects "
            "WHERE validation_count = 0"
        ).fetchone()['cnt']

        total_heals = self._conn.execute(
            "SELECT COALESCE(SUM(heal_count), 0) as cnt FROM page_objects"
        ).fetchone()['cnt']

        return {
            'total_entries': total,
            'active_entries': active,
            'expired_entries': expired,
            'never_validated': never_validated,
            'total_heals': total_heals,
            'avg_heal_per_entry': round(total_heals / max(total, 1), 2),
        }

    def list_all(self) -> list[dict]:
        """List all page objects (for debugging)."""
        rows = self._conn.execute("SELECT * FROM page_objects").fetchall()
        return [dict(r) for r in rows]

    def list_recent(self, limit: int = 50) -> list[dict]:
        """List most recently updated page objects."""
        rows = self._conn.execute(
            "SELECT * FROM page_objects ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]

    # ── Internal ───────────────────────────────────────────

    def close(self):
        self._conn.close()
