"""Trend analysis engine — daily pass rates, defect discovery, module distributions.

Pure SQL-based analytics on the existing stores. No new tables needed.

Usage:
    analyzer = TrendAnalyzer(db_path="data/platform.db")
    pass_rate_trend = analyzer.daily_pass_rate(days=30)
    module_dist = analyzer.failure_by_module(days=30)
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from loguru import logger

from src.storage.execution_store import ExecutionStore
from src.storage.defect_store import DefectStore
from src.storage.plan_store import PlanStore
from src.storage.case_store import CaseStore


class TrendAnalyzer:
    """Read-only analytics on execution and defect data.

    All methods accept a `days` parameter to limit the window.
    """

    def __init__(self, db_path: str = "data/platform.db"):
        self._db_path = db_path

    # ── Pass Rate Trends ─────────────────────────────────────

    def daily_pass_rate(self, days: int = 30) -> list[dict]:
        """Return daily pass rate trend for the last N days.

        Returns:
            List of {date, total, passed, failed, skipped, pass_rate}.
        """
        exec_store = ExecutionStore(self._db_path)
        try:
            executions = exec_store.list_all(limit=2000)
            return self._aggregate_daily_pass_rate(executions, days)
        finally:
            exec_store.close()

    def _aggregate_daily_pass_rate(
        self, executions: list[dict], days: int
    ) -> list[dict]:
        """Aggregate execution records into daily pass rate buckets."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        daily: dict[str, dict] = defaultdict(lambda: {"passed": 0, "failed": 0, "skipped": 0})

        for e in executions:
            exec_at = e.get("executed_at", "")
            if not exec_at:
                continue
            try:
                dt = datetime.fromisoformat(exec_at.replace("Z", "+00:00"))
                if dt.replace(tzinfo=timezone.utc) < cutoff:
                    continue
            except (ValueError, TypeError):
                continue

            day_key = exec_at[:10]
            result = e.get("result", "")
            if result == "通过":
                daily[day_key]["passed"] += 1
            elif result in ("失败", "错误"):
                daily[day_key]["failed"] += 1
            elif result == "跳过":
                daily[day_key]["skipped"] += 1

        result = []
        for i in range(days):
            d = (datetime.now(timezone.utc) - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
            counts = daily.get(d, {"passed": 0, "failed": 0, "skipped": 0})
            total = counts["passed"] + counts["failed"] + counts["skipped"]
            result.append({
                "date": d,
                "total": total,
                "passed": counts["passed"],
                "failed": counts["failed"],
                "skipped": counts["skipped"],
                "pass_rate": round(counts["passed"] / max(total, 1) * 100, 1),
            })

        return result

    # ── Defect Trends ────────────────────────────────────────

    def defect_discovery_rate(self, days: int = 30) -> list[dict]:
        """Return daily defect discovery count for the last N days.

        Returns:
            List of {date, count, critical, major, minor}.
        """
        defect_store = DefectStore(self._db_path)
        try:
            defects = defect_store.list_all(limit=1000)
            return self._aggregate_daily_defects(defects, days)
        finally:
            defect_store.close()

    def _aggregate_daily_defects(
        self, defects: list[dict], days: int
    ) -> list[dict]:
        """Aggregate defect records by day and severity."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        daily: dict[str, dict] = defaultdict(
            lambda: {"count": 0, "critical": 0, "major": 0, "minor": 0}
        )

        for d in defects:
            created = d.get("created_at", "")
            if not created:
                continue
            try:
                dt = datetime.fromisoformat(created.replace("Z", "+00:00"))
                if dt.replace(tzinfo=timezone.utc) < cutoff:
                    continue
            except (ValueError, TypeError):
                continue

            day_key = created[:10]
            daily[day_key]["count"] += 1
            sev = d.get("severity", "一般")
            if sev == "严重":
                daily[day_key]["critical"] += 1
            elif sev == "一般":
                daily[day_key]["major"] += 1
            else:
                daily[day_key]["minor"] += 1

        result = []
        for i in range(days):
            d = (datetime.now(timezone.utc) - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d")
            counts = daily.get(d, {"count": 0, "critical": 0, "major": 0, "minor": 0})
            result.append({"date": d, **counts})

        return result

    # ── Module Failure Distribution ──────────────────────────

    def failure_by_module(self, days: int = 30) -> list[dict]:
        """Return failure count per module for the last N days.

        Returns:
            Sorted list of {module, failures, total, fail_rate}.
        """
        exec_store = ExecutionStore(self._db_path)
        case_store = CaseStore(self._db_path)
        try:
            executions = exec_store.list_all(limit=2000)
            # Filter to recent
            cutoff = datetime.now(timezone.utc) - timedelta(days=days)
            recent = []
            for e in executions:
                exec_at = e.get("executed_at", "")
                if not exec_at:
                    continue
                try:
                    dt = datetime.fromisoformat(exec_at.replace("Z", "+00:00"))
                    if dt.replace(tzinfo=timezone.utc) < cutoff:
                        continue
                except (ValueError, TypeError):
                    continue
                recent.append(e)

            # Map case_id → module
            module_map: dict[str, str] = {}
            for e in recent:
                cid = e.get("case_id", "")
                if cid not in module_map:
                    case = case_store.get(cid)
                    module_map[cid] = case.module_path if case else "未知"

            # Aggregate by module
            stats: dict[str, dict] = defaultdict(lambda: {"failures": 0, "total": 0})
            for e in recent:
                mod = module_map.get(e.get("case_id", ""), "未知")
                stats[mod]["total"] += 1
                if e.get("result", "") in ("失败", "错误"):
                    stats[mod]["failures"] += 1

            result = []
            for mod, counts in stats.items():
                result.append({
                    "module": mod,
                    "failures": counts["failures"],
                    "total": counts["total"],
                    "fail_rate": round(
                        counts["failures"] / max(counts["total"], 1) * 100, 1
                    ),
                })

            result.sort(key=lambda x: x["failures"], reverse=True)
            return result

        finally:
            exec_store.close()
            case_store.close()

    # ── Plan Summary ─────────────────────────────────────────

    def plan_completion_stats(self, days: int = 30) -> list[dict]:
        """Return plan-level completion statistics for recent plans.

        Returns:
            List of {plan_id, plan_name, pass_rate, status, last_run, duration}.
        """
        plan_store = PlanStore(self._db_path)
        try:
            plans = plan_store.list_all(limit=100)
            cutoff = datetime.now(timezone.utc) - timedelta(days=days)

            result = []
            for p in plans:
                last_run = p.get("last_run_at", "")
                if last_run:
                    try:
                        dt = datetime.fromisoformat(last_run.replace("Z", "+00:00"))
                        if dt.replace(tzinfo=timezone.utc) < cutoff:
                            continue
                    except (ValueError, TypeError):
                        pass

                total = p.get("total_cases", 0)
                passed = p.get("passed_cases", 0)
                result.append({
                    "plan_id": p.get("plan_id", ""),
                    "plan_name": p.get("plan_name", ""),
                    "pass_rate": round(passed / max(total, 1) * 100, 1),
                    "status": p.get("status", ""),
                    "last_run": last_run,
                    "duration_ms": p.get("last_run_duration_ms", 0),
                    "total": total,
                    "passed": passed,
                    "failed": p.get("failed_cases", 0),
                })

            return result

        finally:
            plan_store.close_connection()

    # ── Aggregate Summary ────────────────────────────────────

    def summary(self, days: int = 30) -> dict:
        """Return a dashboard-ready summary of key metrics.

        Returns:
            Dict with pass_rate_trend, defect_trend, module_failures,
            total_executions, total_defects, avg_pass_rate.
        """
        pass_rate_trend = self.daily_pass_rate(days)
        defect_trend = self.defect_discovery_rate(days)
        module_failures = self.failure_by_module(days)
        plan_stats = self.plan_completion_stats(days)

        total_exec = sum(d["total"] for d in pass_rate_trend)
        total_def = sum(d["count"] for d in defect_trend)
        avg_pass = (
            round(
                sum(d["passed"] for d in pass_rate_trend)
                / max(total_exec, 1) * 100,
                1,
            )
            if total_exec > 0
            else 0.0
        )

        return {
            "days": days,
            "total_executions": total_exec,
            "total_defects": total_def,
            "avg_pass_rate": avg_pass,
            "pass_rate_trend": pass_rate_trend,
            "defect_trend": defect_trend,
            "module_failures": module_failures[:10],  # Top 10
            "plan_stats": plan_stats,
        }
