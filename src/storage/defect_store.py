"""Phase 1 - SQLite-backed defect/bug records store.

Manages defect lifecycle with status workflow validation.
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.storage.migration import SchemaMigration
from loguru import logger


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS defects (
    bug_id            TEXT PRIMARY KEY,
    bug_title         TEXT NOT NULL,
    severity          TEXT NOT NULL DEFAULT '一般',
    priority          TEXT NOT NULL DEFAULT 'P2',
    status            TEXT NOT NULL DEFAULT '新建',
    case_id           TEXT DEFAULT '',
    exec_id           TEXT DEFAULT '',
    found_version     TEXT NOT NULL DEFAULT '',
    fix_version       TEXT DEFAULT '',
    module_path       TEXT DEFAULT '',
    description       TEXT NOT NULL DEFAULT '',
    expected_behavior TEXT DEFAULT '',
    actual_behavior   TEXT DEFAULT '',
    screenshot        TEXT DEFAULT '',
    log_file          TEXT DEFAULT '',
    assigned_to       TEXT DEFAULT '',
    reported_by       TEXT NOT NULL DEFAULT 'agent-web-01',
    created_at        TEXT NOT NULL,
    resolved_at       TEXT DEFAULT '',
    closed_at         TEXT DEFAULT '',
    tapd_id           TEXT DEFAULT '',
    feishu_msg_id     TEXT DEFAULT '',
    bitable_record_id TEXT DEFAULT '',
    remark            TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_defect_status ON defects(status);
CREATE INDEX IF NOT EXISTS idx_defect_case ON defects(case_id);
CREATE INDEX IF NOT EXISTS idx_defect_exec ON defects(exec_id);
"""

# ── Status Workflow ──────────────────────────────────────

VALID_TRANSITIONS = {
    '新建':    ['已确认', '已关闭'],
    '已确认':  ['修复中', '已关闭'],
    '修复中':  ['已修复', '已确认'],
    '已修复':  ['待验收'],
    '待验收':  ['已关闭', '修复中'],
    '已关闭':  ['新建'],  # Reopen
}


def validate_transition(current: str, new: str) -> bool:
    """Validate a status transition. Raises ValueError if invalid."""
    if current == new:
        return True
    valid = VALID_TRANSITIONS.get(current, [])
    if new not in valid:
        raise ValueError(
            f"无效状态转换: '{current}' → '{new}'。"
            f"允许的目标状态: {valid}"
        )
    return True


class DefectStore(SchemaMigration):
    """SQLite-backed defect repository with status workflow."""

    _migrations = [
        (1, "baseline: defects table", ""),
        (2, "add bitable_record_id column",
         "ALTER TABLE defects ADD COLUMN bitable_record_id TEXT DEFAULT '';"),
    ]

    def __init__(self, db_path: str = "data/platform.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(CREATE_TABLE_SQL)
        self._conn.commit()
        self._apply_migrations()
        logger.debug(f"DefectStore 已初始化: {self.db_path}")

    # ── CRUD ──────────────────────────────────────────────

    def insert(self, *, bug_title: str, severity: str = "一般",
               priority: str = "P2", description: str = "",
               case_id: str = "", exec_id: str = "",
               found_version: str = "", module_path: str = "",
               expected_behavior: str = "", actual_behavior: str = "",
               screenshot: str = "", log_file: str = "",
               assigned_to: str = "", reported_by: str = "agent-web-01",
               remark: str = "") -> str:
        """Create a new defect. Returns bug_id."""
        bug_id = self._generate_bug_id()
        now = datetime.now(timezone.utc).isoformat()

        self._conn.execute("""
            INSERT INTO defects
                (bug_id, bug_title, severity, priority, status,
                 case_id, exec_id, found_version, fix_version,
                 module_path, description, expected_behavior,
                 actual_behavior, screenshot, log_file,
                 assigned_to, reported_by, created_at,
                 tapd_id, feishu_msg_id, bitable_record_id, remark)
            VALUES (?, ?, ?, ?, '新建', ?, ?, ?, '', ?, ?, ?, ?, ?, ?, ?, ?, ?, '', '', '', ?)
        """, (
            bug_id, bug_title, severity, priority,
            case_id, exec_id, found_version,
            module_path, description, expected_behavior,
            actual_behavior, screenshot, log_file,
            assigned_to, reported_by, now, remark
        ))
        self._conn.commit()
        logger.info(f"缺陷已创建: {bug_id} [{severity}] {bug_title[:60]}")
        return bug_id

    def get(self, bug_id: str) -> Optional[dict]:
        """Get a single defect."""
        row = self._conn.execute(
            "SELECT * FROM defects WHERE bug_id = ?", (bug_id,)
        ).fetchone()
        return dict(row) if row else None

    def update_status(self, bug_id: str, new_status: str, *,
                       resolved_at: str = None, closed_at: str = None,
                       fix_version: str = None) -> bool:
        """Update defect status with workflow validation."""
        current = self.get(bug_id)
        if not current:
            logger.warning(f"缺陷不存在: {bug_id}")
            return False

        validate_transition(current['status'], new_status)

        now = datetime.now(timezone.utc).isoformat()
        updates = ["status = ?"]
        params = [new_status]

        if new_status == '已修复':
            updates.append("resolved_at = ?")
            params.append(resolved_at or now)
            if fix_version:
                updates.append("fix_version = ?")
                params.append(fix_version)
        elif new_status == '已关闭':
            updates.append("closed_at = ?")
            params.append(closed_at or now)

        params.append(bug_id)
        self._conn.execute(
            f"UPDATE defects SET {', '.join(updates)} WHERE bug_id = ?",
            params
        )
        self._conn.commit()
        logger.info(f"缺陷状态: {bug_id} {current['status']} → {new_status}")
        return True

    def get_by_case(self, case_id: str) -> list[dict]:
        """Get defects found by a specific test case."""
        rows = self._conn.execute(
            "SELECT * FROM defects WHERE case_id = ? ORDER BY created_at DESC",
            (case_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_by_exec(self, exec_id: str) -> list[dict]:
        """Get defects from a specific execution."""
        rows = self._conn.execute(
            "SELECT * FROM defects WHERE exec_id = ? ORDER BY created_at DESC",
            (exec_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def list_open(self) -> list[dict]:
        """Get all open defects (not closed)."""
        rows = self._conn.execute(
            "SELECT * FROM defects WHERE status != '已关闭' ORDER BY priority, created_at DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    def list_by_status(self, status: str) -> list[dict]:
        """Get defects by status."""
        rows = self._conn.execute(
            "SELECT * FROM defects WHERE status = ? ORDER BY created_at DESC",
            (status,)
        ).fetchall()
        return [dict(r) for r in rows]

    def list_all(self, limit: int = 500) -> list[dict]:
        """Get all defects (capped for analytics and reporting)."""
        rows = self._conn.execute(
            "SELECT * FROM defects ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def list_recent(self, limit: int = 10) -> list[dict]:
        """Get most recent defects (non-closed first, then by recency)."""
        rows = self._conn.execute(
            "SELECT * FROM defects WHERE status != '已关闭' ORDER BY created_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def assign(self, bug_id: str, assigned_to: str) -> bool:
        """Assign defect to a person."""
        result = self._conn.execute(
            "UPDATE defects SET assigned_to = ? WHERE bug_id = ?",
            (assigned_to, bug_id)
        )
        self._conn.commit()
        return result.rowcount > 0

    def update_feishu_msg_id(self, bug_id: str, msg_id: str) -> bool:
        """Record the Feishu message_id for card update capability."""
        result = self._conn.execute(
            "UPDATE defects SET feishu_msg_id = ? WHERE bug_id = ?",
            (msg_id, bug_id)
        )
        self._conn.commit()
        return result.rowcount > 0

    def count_open(self) -> int:
        """Count open defects."""
        row = self._conn.execute(
            "SELECT COUNT(*) as cnt FROM defects WHERE status != '已关闭'"
        ).fetchone()
        return row['cnt'] if row else 0

    # ── Helpers ───────────────────────────────────────────

    def _generate_bug_id(self) -> str:
        """Generate next bug_id: BUG-{YYYYMMDD}-{NNNN}.

        Uses BEGIN IMMEDIATE transaction to prevent races under concurrency.
        """
        today = datetime.now(timezone.utc).strftime('%Y%m%d')
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            row = self._conn.execute(
                "SELECT bug_id FROM defects WHERE bug_id LIKE ? "
                "ORDER BY bug_id DESC LIMIT 1",
                (f"BUG-{today}-%",)
            ).fetchone()

            if row:
                last_num = int(row['bug_id'].split('-')[-1])
                next_num = last_num + 1
            else:
                next_num = 1

        return f"BUG-{today}-{next_num:04d}"

    def close(self):
        """Close the database connection."""
        self._conn.close()
