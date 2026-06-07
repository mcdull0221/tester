"""Cron-based test plan scheduler — background thread for scheduled execution.

Design:
- Lightweight in-process thread (no system cron dependency)
- Checks every 60s for due plans
- Delegates to ExecutionScheduler.run_plan()
- Survives individual plan failures (catches and logs)
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from loguru import logger


def parse_cron(cron_expr: str) -> bool:
    """Validate a 5-field cron expression and check if current time matches.

    Supports: * wildcard, comma-separated values, ranges (a-b), step (/n).
    Does NOT support: month/day names, L/W, ? (use external library for full cron).

    Returns True if the current minute matches the cron schedule.
    """
    try:
        now = datetime.now()
        fields = cron_expr.strip().split()
        if len(fields) != 5:
            return False

        minute, hour, dom, month, dow = fields
        current = [now.minute, now.hour, now.day, now.month, now.weekday()]

        def _matches(field: str, current_val: int) -> bool:
            if field == "*":
                return True
            for part in field.split(","):
                if "/" in part:
                    base, step = part.split("/")
                    step = int(step)
                    if base == "*":
                        if current_val % step == 0:
                            return True
                    else:
                        base_int = int(base) if base.isdigit() else 0
                        if current_val >= base_int and (current_val - base_int) % step == 0:
                            return True
                elif "-" in part:
                    lo, hi = part.split("-")
                    if int(lo) <= current_val <= int(hi):
                        return True
                elif part.isdigit():
                    if int(part) == current_val:
                        return True
            return False

        return all(_matches(f, c) for f, c in zip(fields, current))
    except Exception:
        return False


class CronScheduler:
    """Background thread that checks for due test plans and executes them.

    Usage:
        scheduler = CronScheduler(db_path="data/platform.db")
        scheduler.start()
        # ... runs in background ...
        scheduler.stop()
    """

    def __init__(
        self,
        db_path: str = "data/platform.db",
        poll_interval: int = 60,
        max_workers: int = 2,
        headless: bool = True,
    ):
        self._db_path = db_path
        self._poll_interval = poll_interval
        self._max_workers = max_workers
        self._headless = headless
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        """Start the scheduler background thread."""
        if self._thread and self._thread.is_alive():
            logger.warning("[CronScheduler] Already running")
            return

        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="cron-scheduler")
        self._thread.start()
        logger.info(
            f"[CronScheduler] Started (poll={self._poll_interval}s, "
            f"workers={self._max_workers})"
        )

    def stop(self) -> None:
        """Signal the scheduler to stop and wait for the thread."""
        if not self._thread or not self._thread.is_alive():
            return

        logger.info("[CronScheduler] Stopping...")
        self._stop_event.set()
        self._thread.join(timeout=10)
        logger.info("[CronScheduler] Stopped")

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # ── Internal ────────────────────────────────────────────

    def _loop(self) -> None:
        """Main loop: poll for due plans, execute them, sleep, repeat."""
        while not self._stop_event.is_set():
            try:
                self._tick()
            except Exception as e:
                logger.error(f"[CronScheduler] Tick error: {e}")
            self._stop_event.wait(self._poll_interval)

    def _tick(self) -> None:
        """Check all plans with cron expressions and execute due ones."""
        from src.storage.plan_store import PlanStore

        store = PlanStore(self._db_path)
        try:
            plans = store.list_all(limit=100)
            due_plans = []

            for plan in plans:
                cron_expr = plan.get("cron_expression", "")
                if not cron_expr:
                    continue

                plan_status = plan.get("status", "")
                if plan_status not in ("待执行",):
                    continue

                if not parse_cron(cron_expr):
                    continue

                # Check next_run_at to avoid duplicate runs within the same minute
                plan_id = plan.get("plan_id", "")
                next_run = plan.get("next_run_at", "")
                now_iso = datetime.now(timezone.utc).isoformat()

                if next_run and next_run > now_iso:
                    continue

                due_plans.append(plan_id)

            if due_plans:
                logger.info(f"[CronScheduler] Due plans: {due_plans}")
                for plan_id in due_plans:
                    self._execute_plan(plan_id, store)

        finally:
            store.close_connection()

    def _execute_plan(self, plan_id: str, store) -> None:
        """Execute a single due plan in a safe wrapper."""
        from src.engines.execution_scheduler import ExecutionScheduler

        plan = store.get(plan_id)
        if not plan:
            return

        plan_name = plan.get("plan_name", plan_id)
        logger.info(f"[CronScheduler] Executing: {plan_name} ({plan_id})")

        try:
            # Update next_run_at to prevent duplicate runs
            from datetime import timedelta
            next_run = (datetime.now(timezone.utc) + timedelta(minutes=5)).isoformat()
            store.update(plan_id, next_run_at=next_run)

            scheduler = ExecutionScheduler(
                max_workers=self._max_workers,
                headless=self._headless,
                db_path=self._db_path,
            )
            summary = scheduler.run_plan(plan_id)
            scheduler.close()

            logger.info(
                f"[CronScheduler] {plan_id} done: "
                f"{summary.passed}P/{summary.failed}F/{summary.skipped}S "
                f"({summary.duration_ms}ms)"
            )
        except Exception as e:
            logger.error(f"[CronScheduler] Failed to execute plan {plan_id}: {e}")
