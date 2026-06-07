"""Phase 1 - SQLite-backed execution records store.

Stores audit trail for every test case execution.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.storage.migration import SchemaMigration
from loguru import logger


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS execution_records (
    exec_id          TEXT PRIMARY KEY,
    case_id          TEXT NOT NULL,
    exec_at          TEXT NOT NULL,
    exec_by          TEXT DEFAULT '',
    exec_env         TEXT NOT NULL DEFAULT '',
    exec_duration_ms INTEGER DEFAULT 0,
    exec_result      TEXT NOT NULL,
    step_results     TEXT DEFAULT '[]',
    fail_reason      TEXT DEFAULT '',
    fail_screenshot  TEXT DEFAULT '',
    full_screenshots TEXT DEFAULT '[]',
    log_file         TEXT DEFAULT '',
    bug_id           TEXT DEFAULT '',
    retry_count      INTEGER DEFAULT 0,
    session_id       TEXT DEFAULT '',
    remark           TEXT DEFAULT '',
    exec_driver      TEXT NOT NULL DEFAULT 'playwright',
    midscene_stats   TEXT
);

CREATE INDEX IF NOT EXISTS idx_exec_case ON execution_records(case_id);
CREATE INDEX IF NOT EXISTS idx_exec_at ON execution_records(exec_at);
CREATE INDEX IF NOT EXISTS idx_exec_result ON execution_records(exec_result);
CREATE INDEX IF NOT EXISTS idx_exec_session ON execution_records(session_id);
"""


class ExecutionStore(SchemaMigration):
    """SQLite-backed execution records repository."""

    _migrations = [
        (1, "baseline: execution_records table", ""),
        (2, "add exec_driver column", "ALTER TABLE execution_records ADD COLUMN exec_driver TEXT NOT NULL DEFAULT 'playwright';"),
        (3, "add midscene_stats column", "ALTER TABLE execution_records ADD COLUMN midscene_stats TEXT;"),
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
        logger.debug(f"ExecutionStore 已初始化: {self.db_path}")

    # ── CRUD ──────────────────────────────────────────────

    def insert(self, *, case_id: str, exec_result: str,
               step_results: Optional[list[dict]] = None,
               fail_reason: str = "", fail_screenshot: str = "",
               exec_duration_ms: int = 0, exec_by: str = "",
               exec_env: str = "", retry_count: int = 0,
               session_id: str = "", bug_id: str = "",
               remark: str = "",
               exec_driver: str = "playwright",
               midscene_stats: Optional[dict] = None) -> str:
        """Insert an execution record. Returns exec_id."""
        exec_id = self._generate_exec_id()
        now = datetime.now(timezone.utc).isoformat()

        self._conn.execute("""
            INSERT INTO execution_records
                (exec_id, case_id, exec_at, exec_by, exec_env,
                 exec_duration_ms, exec_result, step_results,
                 fail_reason, fail_screenshot, full_screenshots,
                 log_file, bug_id, retry_count, session_id, remark,
                 exec_driver, midscene_stats)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            exec_id, case_id, now, exec_by, exec_env,
            exec_duration_ms, exec_result,
            json.dumps(step_results or [], ensure_ascii=False),
            fail_reason, fail_screenshot,
            json.dumps([], ensure_ascii=False),
            "", bug_id, retry_count, session_id, remark,
            exec_driver,
            json.dumps(midscene_stats, ensure_ascii=False) if midscene_stats else None,
        ))
        self._conn.commit()
        logger.debug(f"执行记录已入库: {exec_id} → case={case_id} result={exec_result}")
        return exec_id

    def insert_from_result(self, result, *,
                            exec_env: str = "", exec_by: str = "",
                            fail_screenshot: str = "",
                            session_id: str = "") -> str:
        """Convenience: insert from an ExecutionResult dataclass.

        Parameters:
        - result: ExecutionResult from WebDriver.execute_case()
        """
        step_dicts = [
            {
                'step': sr.step, 'result': sr.result,
                'duration_ms': sr.duration_ms, 'error': sr.error,
                'screenshot': sr.screenshot,
            }
            for sr in result.step_results
        ]

        return self.insert(
            case_id=result.case_id,
            exec_result=result.result,
            step_results=step_dicts,
            fail_reason=result.fail_reason,
            fail_screenshot=fail_screenshot or result.fail_screenshot,
            exec_duration_ms=result.duration_ms,
            exec_by=exec_by,
            exec_env=exec_env,
            session_id=session_id,
            exec_driver=result.runner_used or "playwright",
            midscene_stats=result.midscene_stats,
        )

    def get(self, exec_id: str) -> Optional[dict]:
        """Get a single execution record."""
        row = self._conn.execute(
            "SELECT * FROM execution_records WHERE exec_id = ?", (exec_id,)
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        d['step_results'] = json.loads(d.get('step_results', '[]'))
        d['full_screenshots'] = json.loads(d.get('full_screenshots', '[]'))
        stats_raw = d.get('midscene_stats')
        d['midscene_stats'] = json.loads(stats_raw) if stats_raw else None
        return d

    def get_by_case(self, case_id: str, limit: int = 20) -> list[dict]:
        """Get execution history for a test case, most recent first."""
        rows = self._conn.execute("""
            SELECT * FROM execution_records
            WHERE case_id = ?
            ORDER BY exec_at DESC
            LIMIT ?
        """, (case_id, limit)).fetchall()
        return [dict(r) for r in rows]

    def get_by_session(self, session_id: str) -> list[dict]:
        """Get all records from a session."""
        rows = self._conn.execute(
            "SELECT * FROM execution_records WHERE session_id = ? ORDER BY exec_at",
            (session_id,)
        ).fetchall()
        return [dict(r) for r in rows]

    def list_recent(self, limit: int = 50, *, days: int = None) -> list[dict]:
        """Get most recent executions, optionally filtered by days."""
        if days is not None:
            from datetime import timedelta
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
            rows = self._conn.execute(
                "SELECT * FROM execution_records WHERE exec_at >= ? ORDER BY exec_at DESC LIMIT ?",
                (cutoff, limit),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM execution_records ORDER BY exec_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_all(self, limit: int = 2000) -> list[dict]:
        """Get all executions (capped for analytics)."""
        rows = self._conn.execute(
            "SELECT * FROM execution_records ORDER BY exec_at DESC LIMIT ?",
            (limit,)
        ).fetchall()
        return [dict(r) for r in rows]

    def get_statistics(self, *, days: int = 7) -> dict:
        """Get execution stats for the recent period."""
        since = datetime.now(timezone.utc).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        # Calculate the cutoff date
        from datetime import timedelta
        cutoff = (since - timedelta(days=days - 1)).isoformat()

        total_row = self._conn.execute("""
            SELECT COUNT(*) as cnt FROM execution_records
            WHERE exec_at >= ?
        """, (cutoff,)).fetchone()

        pass_row = self._conn.execute("""
            SELECT COUNT(*) as cnt FROM execution_records
            WHERE exec_at >= ? AND exec_result = '通过'
        """, (cutoff,)).fetchone()

        fail_row = self._conn.execute("""
            SELECT COUNT(*) as cnt FROM execution_records
            WHERE exec_at >= ? AND exec_result = '失败'
        """, (cutoff,)).fetchone()

        total = total_row['cnt'] if total_row else 0
        passed = pass_row['cnt'] if pass_row else 0
        failed = fail_row['cnt'] if fail_row else 0

        return {
            'total': total,
            'passed': passed,
            'failed': failed,
            'errors': total - passed - failed,
            'pass_rate': round(passed / max(total, 1) * 100, 1),
            'days': days,
        }

    def get_daily_stats(self, *, days: int = 7) -> list[dict]:
        """Get per-day execution statistics for trend charts.

        Returns list of {date, total, passed, failed, pass_rate} sorted by date ASC.
        """
        from datetime import timedelta
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

        rows = self._conn.execute("""
            SELECT
                DATE(exec_at) as date,
                COUNT(*) as total,
                SUM(CASE WHEN exec_result = '通过' THEN 1 ELSE 0 END) as passed,
                SUM(CASE WHEN exec_result IN ('失败', '错误') THEN 1 ELSE 0 END) as failed
            FROM execution_records
            WHERE exec_at >= ?
            GROUP BY DATE(exec_at)
            ORDER BY date ASC
        """, (cutoff,)).fetchall()

        return [
            {
                "date": r["date"],
                "total": r["total"],
                "passed": r["passed"],
                "failed": r["failed"],
                "pass_rate": round(r["passed"] / max(r["total"], 1) * 100, 1),
            }
            for r in rows
        ]

    def link_bug(self, exec_id: str, bug_id: str) -> bool:
        """Link a defect to this execution record."""
        result = self._conn.execute(
            "UPDATE execution_records SET bug_id = ? WHERE exec_id = ?",
            (bug_id, exec_id)
        )
        self._conn.commit()
        return result.rowcount > 0

    # ── Helpers ───────────────────────────────────────────

    def _generate_exec_id(self) -> str:
        """Generate next exec_id: EXEC-{YYYYMMDD}-{NNNN}.

        Uses BEGIN IMMEDIATE transaction to prevent races under concurrency.
        """
        today = datetime.now(timezone.utc).strftime('%Y%m%d')
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            row = self._conn.execute(
                "SELECT exec_id FROM execution_records WHERE exec_id LIKE ? "
                "ORDER BY exec_id DESC LIMIT 1",
                (f"EXEC-{today}-%",)
            ).fetchone()

            if row:
                last_num = int(row['exec_id'].split('-')[-1])
                next_num = last_num + 1
            else:
                next_num = 1

        return f"EXEC-{today}-{next_num:04d}"

    def close(self):
        """Close the database connection."""
        self._conn.close()
