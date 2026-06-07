"""Phase 3 - SQLite-backed test plan storage.

Manages test plans that group test cases for batch execution.
Follows the same pattern as CaseStore and ExecutionStore.
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.storage.migration import SchemaMigration
from loguru import logger


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS test_plans (
    plan_id              TEXT PRIMARY KEY,
    plan_name            TEXT NOT NULL,
    plan_type            TEXT NOT NULL DEFAULT '自定义',
    case_ids             TEXT NOT NULL DEFAULT '[]',
    trigger_type         TEXT NOT NULL DEFAULT '手动',
    status               TEXT NOT NULL DEFAULT '待执行',
    total_cases          INTEGER DEFAULT 0,
    passed_cases         INTEGER DEFAULT 0,
    failed_cases         INTEGER DEFAULT 0,
    skipped_cases        INTEGER DEFAULT 0,
    last_run_at          TEXT DEFAULT '',
    last_run_duration_ms INTEGER DEFAULT 0,
    created_at           TEXT NOT NULL,
    created_by           TEXT DEFAULT '',
    remark               TEXT DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_plan_status ON test_plans(status);
CREATE INDEX IF NOT EXISTS idx_plan_type ON test_plans(plan_type);
CREATE INDEX IF NOT EXISTS idx_plan_created ON test_plans(created_at);
"""

# Valid status transitions
STATUS_TRANSITIONS = {
    "待执行": ["执行中", "已关闭"],
    "执行中": ["已完成", "已关闭"],
    "已完成": ["待执行", "已关闭"],
    "已关闭": [],  # Terminal state
}

VALID_PLAN_TYPES = {"冒烟测试", "回归测试", "全量测试", "自定义"}
VALID_TRIGGER_TYPES = {"手动", "定时", "CI触发"}


class PlanStore(SchemaMigration):
    """SQLite-backed test plan repository.

    Usage:
        store = PlanStore()
        plan_id = store.insert(
            plan_name="每日冒烟",
            plan_type="冒烟测试",
            case_ids=["TC-20250101-0001", "TC-20250101-0002"],
        )
        plans = store.list_all(status="待执行")
        store.update_status(plan_id, "执行中")
        store.close()
    """

    _migrations = [
        (1, "baseline: test_plans table", ""),
        (2, "add cron scheduling fields",
         "ALTER TABLE test_plans ADD COLUMN cron_expression TEXT DEFAULT '';"
         "ALTER TABLE test_plans ADD COLUMN next_run_at TEXT DEFAULT '';"),
    ]

    def __init__(self, db_path: str = "data/platform.db"):
        self._db_path = Path(db_path)
        self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(CREATE_TABLE_SQL)
        self._conn.commit()
        self._apply_migrations()

    # ── Core CRUD ──────────────────────────────────────────

    def insert(
        self,
        plan_name: str,
        plan_type: str = "自定义",
        case_ids: Optional[list[str]] = None,
        trigger_type: str = "手动",
        created_by: str = "",
    ) -> str:
        """Insert a new test plan.

        Args:
            plan_name: Human-readable plan name.
            plan_type: One of 冒烟测试/回归测试/全量测试/自定义.
            case_ids: List of case IDs to include.
            trigger_type: One of 手动/定时/CI触发.
            created_by: Creator identifier.

        Returns:
            The generated plan_id (PLAN-YYYYMMDD-NNN).
        """
        if plan_type not in VALID_PLAN_TYPES:
            raise ValueError(
                f"Invalid plan_type '{plan_type}'. Must be one of: {VALID_PLAN_TYPES}"
            )
        if trigger_type not in VALID_TRIGGER_TYPES:
            raise ValueError(
                f"Invalid trigger_type '{trigger_type}'. Must be one of: {VALID_TRIGGER_TYPES}"
            )

        case_ids = case_ids or []
        plan_id = self._generate_id()
        total = len(case_ids)

        self._conn.execute(
            """INSERT INTO test_plans
               (plan_id, plan_name, plan_type, case_ids, trigger_type,
                status, total_cases, created_at, created_by)
               VALUES (?, ?, ?, ?, ?, '待执行', ?, ?, ?)""",
            (
                plan_id,
                plan_name,
                plan_type,
                json.dumps(case_ids, ensure_ascii=False),
                trigger_type,
                total,
                datetime.now(timezone.utc).isoformat(),
                created_by,
            ),
        )
        self._conn.commit()
        logger.info(f"[PlanStore] Created plan '{plan_name}' ({plan_id}) with {total} cases")
        return plan_id

    def get(self, plan_id: str) -> Optional[dict]:
        """Get a plan by ID.

        Returns:
            Dict with all plan fields, or None if not found.
        """
        row = self._conn.execute(
            "SELECT * FROM test_plans WHERE plan_id = ?", (plan_id,)
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        # Deserialize JSON fields
        result["case_ids"] = json.loads(result.get("case_ids", "[]"))
        return result

    def list_all(
        self,
        status: Optional[str] = None,
        plan_type: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict]:
        """List plans with optional filters.

        Args:
            status: Filter by status (待执行/执行中/已完成/已关闭).
            plan_type: Filter by plan type.
            limit: Maximum plans to return.

        Returns:
            List of plan dicts, most recent first.
        """
        query = "SELECT * FROM test_plans WHERE 1=1"
        params: list = []

        if status:
            query += " AND status = ?"
            params.append(status)
        if plan_type:
            query += " AND plan_type = ?"
            params.append(plan_type)

        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(limit)

        rows = self._conn.execute(query, params).fetchall()
        results: list[dict] = []
        for row in rows:
            d = dict(row)
            d["case_ids"] = json.loads(d.get("case_ids", "[]"))
            results.append(d)
        return results

    def count(self, status: Optional[str] = None) -> int:
        """Count plans, optionally filtered by status."""
        if status:
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM test_plans WHERE status = ?",
                (status,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM test_plans"
            ).fetchone()
        return row["cnt"] if row else 0

    # ── Status Management ──────────────────────────────────

    def update_status(self, plan_id: str, new_status: str) -> None:
        """Update plan status with transition validation.

        Args:
            plan_id: The plan ID.
            new_status: Target status.

        Raises:
            ValueError: If the status transition is invalid.
        """
        current = self.get(plan_id)
        if current is None:
            raise ValueError(f"Plan not found: {plan_id}")

        current_status = current["status"]
        allowed = STATUS_TRANSITIONS.get(current_status, [])
        if new_status not in allowed:
            raise ValueError(
                f"Invalid status transition: '{current_status}' → '{new_status}'. "
                f"Allowed: {allowed}"
            )

        self._conn.execute(
            "UPDATE test_plans SET status = ? WHERE plan_id = ?",
            (new_status, plan_id),
        )
        self._conn.commit()

    def update(self, plan_id: str, **kwargs) -> None:
        """Partial update of plan fields. Only updates provided kwargs.

        Supported keys: cron_expression, next_run_at, plan_name, remark.
        """
        allowed = {"cron_expression", "next_run_at", "plan_name", "remark"}
        updates = {k: v for k, v in kwargs.items() if k in allowed}
        if not updates:
            return

        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [plan_id]
        self._conn.execute(
            f"UPDATE test_plans SET {set_clause} WHERE plan_id = ?",
            values,
        )
        self._conn.commit()
        logger.info(f"[PlanStore] Plan {plan_id} updated: {list(updates.keys())}")

    def close(self, plan_id: str) -> None:
        """Close a plan (convenience wrapper)."""
        self.update_status(plan_id, "已关闭")

    # ── Case Management ────────────────────────────────────

    def add_cases(self, plan_id: str, new_case_ids: list[str]) -> None:
        """Append case IDs to an existing plan.

        Args:
            plan_id: The plan ID.
            new_case_ids: Case IDs to add (duplicates are skipped).
        """
        current = self.get(plan_id)
        if current is None:
            raise ValueError(f"Plan not found: {plan_id}")

        existing = set(current["case_ids"])
        added = [cid for cid in new_case_ids if cid not in existing]
        if not added:
            return

        updated_ids = current["case_ids"] + added
        new_total = len(updated_ids)

        self._conn.execute(
            "UPDATE test_plans SET case_ids = ?, total_cases = ? WHERE plan_id = ?",
            (json.dumps(updated_ids, ensure_ascii=False), new_total, plan_id),
        )
        self._conn.commit()
        logger.info(f"[PlanStore] Added {len(added)} cases to plan {plan_id} (total: {new_total})")

    def remove_cases(self, plan_id: str, remove_case_ids: list[str]) -> None:
        """Remove case IDs from an existing plan.

        Args:
            plan_id: The plan ID.
            remove_case_ids: Case IDs to remove.
        """
        current = self.get(plan_id)
        if current is None:
            raise ValueError(f"Plan not found: {plan_id}")

        remove_set = set(remove_case_ids)
        updated_ids = [cid for cid in current["case_ids"] if cid not in remove_set]
        new_total = len(updated_ids)

        self._conn.execute(
            "UPDATE test_plans SET case_ids = ?, total_cases = ? WHERE plan_id = ?",
            (json.dumps(updated_ids, ensure_ascii=False), new_total, plan_id),
        )
        self._conn.commit()
        logger.info(
            f"[PlanStore] Removed {len(current['case_ids']) - new_total} cases "
            f"from plan {plan_id} (total: {new_total})"
        )

    # ── Statistics ─────────────────────────────────────────

    def update_stats(
        self,
        plan_id: str,
        total: Optional[int] = None,
        passed: Optional[int] = None,
        failed: Optional[int] = None,
        skipped: Optional[int] = None,
        duration_ms: Optional[int] = None,
    ) -> None:
        """Update execution statistics for a plan.

        Args:
            plan_id: The plan ID.
            total: Total cases count.
            passed: Passed cases count.
            failed: Failed cases count.
            skipped: Skipped cases count.
            duration_ms: Execution duration in milliseconds.
        """
        updates: list[str] = []
        params: list = []

        if total is not None:
            updates.append("total_cases = ?")
            params.append(total)
        if passed is not None:
            updates.append("passed_cases = ?")
            params.append(passed)
        if failed is not None:
            updates.append("failed_cases = ?")
            params.append(failed)
        if skipped is not None:
            updates.append("skipped_cases = ?")
            params.append(skipped)
        if duration_ms is not None:
            updates.append("last_run_duration_ms = ?")
            params.append(duration_ms)

        if not updates:
            return

        # Always update last_run_at when stats are updated
        updates.append("last_run_at = ?")
        params.append(datetime.now(timezone.utc).isoformat())

        params.append(plan_id)
        query = f"UPDATE test_plans SET {', '.join(updates)} WHERE plan_id = ?"
        self._conn.execute(query, params)
        self._conn.commit()

    def get_summary(self) -> dict:
        """Get a summary of all plans for dashboard display."""
        total = self.count()
        pending = self.count(status="待执行")
        running = self.count(status="执行中")
        completed = self.count(status="已完成")
        closed = self.count(status="已关闭")

        return {
            "total_plans": total,
            "pending": pending,
            "running": running,
            "completed": completed,
            "closed": closed,
        }

    # ── Internal ───────────────────────────────────────────

    def _generate_id(self) -> str:
        """Generate a unique plan ID: PLAN-YYYYMMDD-NNN.

        Uses BEGIN IMMEDIATE transaction to prevent races under concurrency.
        """
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM test_plans WHERE plan_id LIKE ?",
                (f"PLAN-{today}-%",),
            ).fetchone()
            seq = (row["cnt"] if row else 0) + 1
        return f"PLAN-{today}-{seq:03d}"

    def close_connection(self) -> None:
        """Close the database connection."""
        if self._conn:
            self._conn.close()
            self._conn = None
