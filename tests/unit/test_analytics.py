"""Tests for TrendAnalyzer — daily pass rates, defect discovery, module distribution."""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime, timezone


class TestTrendAnalyzer:
    """Tests for the TrendAnalyzer class."""

    def test_init(self):
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")
        assert analyzer._db_path == ":memory:"

    def test_daily_pass_rate_empty(self):
        """Returns empty trend when there are no executions."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        with patch("src.analytics.trend_analyzer.ExecutionStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = []
            mock_cls.return_value.close = MagicMock()

            result = analyzer.daily_pass_rate(days=7)
            assert len(result) == 7
            for day in result:
                assert day["total"] == 0
                assert day["pass_rate"] == 0.0

    def test_daily_pass_rate_with_data(self):
        """Aggregates execution data into daily pass rate buckets."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        executions = [
            {"result": "通过", "executed_at": f"{today}T10:00:00Z"},
            {"result": "通过", "executed_at": f"{today}T11:00:00Z"},
            {"result": "失败", "executed_at": f"{today}T12:00:00Z"},
        ]

        with patch("src.analytics.trend_analyzer.ExecutionStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = executions
            mock_cls.return_value.close = MagicMock()

            result = analyzer.daily_pass_rate(days=7)

            # Find today's bucket
            today_bucket = [d for d in result if d["date"] == today]
            assert len(today_bucket) == 1
            assert today_bucket[0]["total"] == 3
            assert today_bucket[0]["passed"] == 2
            assert today_bucket[0]["failed"] == 1
            assert today_bucket[0]["pass_rate"] == 66.7

    def test_daily_pass_rate_filters_by_days(self):
        """Old executions are excluded from the window."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        from datetime import timedelta
        analyzer = TrendAnalyzer(db_path=":memory:")

        old_date = (datetime.now(timezone.utc) - timedelta(days=40)).strftime("%Y-%m-%d")
        executions = [
            {"result": "通过", "executed_at": f"{old_date}T10:00:00Z"},
        ]

        with patch("src.analytics.trend_analyzer.ExecutionStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = executions
            mock_cls.return_value.close = MagicMock()

            result = analyzer.daily_pass_rate(days=7)
            for day in result:
                assert day["total"] == 0  # Old execution excluded

    def test_daily_pass_rate_handles_missing_date(self):
        """Executions without executed_at are skipped."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        executions = [
            {"result": "通过", "executed_at": ""},
            {"result": "失败"},
        ]

        with patch("src.analytics.trend_analyzer.ExecutionStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = executions
            mock_cls.return_value.close = MagicMock()

            result = analyzer.daily_pass_rate(days=7)
            for day in result:
                assert day["total"] == 0

    def test_defect_discovery_rate_empty(self):
        """Returns empty defect trend when there are no defects."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        with patch("src.analytics.trend_analyzer.DefectStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = []
            mock_cls.return_value.close = MagicMock()

            result = analyzer.defect_discovery_rate(days=7)
            assert len(result) == 7
            for day in result:
                assert day["count"] == 0

    def test_defect_discovery_rate_with_data(self):
        """Aggregates defect data by severity and day."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        defects = [
            {"severity": "严重", "created_at": f"{today}T10:00:00Z"},
            {"severity": "一般", "created_at": f"{today}T11:00:00Z"},
            {"severity": "轻微", "created_at": f"{today}T12:00:00Z"},
        ]

        with patch("src.analytics.trend_analyzer.DefectStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = defects
            mock_cls.return_value.close = MagicMock()

            result = analyzer.defect_discovery_rate(days=7)
            today_bucket = [d for d in result if d["date"] == today]
            assert len(today_bucket) == 1
            assert today_bucket[0]["count"] == 3
            assert today_bucket[0]["critical"] == 1
            assert today_bucket[0]["major"] == 1
            assert today_bucket[0]["minor"] == 1

    def test_failure_by_module_empty(self):
        """Returns empty list when no executions."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        with patch("src.analytics.trend_analyzer.ExecutionStore") as mock_exec, \
             patch("src.analytics.trend_analyzer.CaseStore") as mock_case:

            mock_exec.return_value.list_all.return_value = []
            mock_exec.return_value.close = MagicMock()
            mock_case.return_value.close = MagicMock()

            result = analyzer.failure_by_module(days=7)
            assert result == []

    def test_failure_by_module_with_data(self):
        """Aggregates failures by module path."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        from datetime import datetime, timezone
        analyzer = TrendAnalyzer(db_path=":memory:")

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        executions = [
            {"case_id": "TC-001", "result": "失败", "executed_at": f"{today}T10:00:00Z"},
            {"case_id": "TC-001", "result": "通过", "executed_at": f"{today}T11:00:00Z"},
            {"case_id": "TC-002", "result": "失败", "executed_at": f"{today}T12:00:00Z"},
        ]

        mock_case_obj = MagicMock()
        mock_case_obj.module_path = "登录模块"

        with patch("src.analytics.trend_analyzer.ExecutionStore") as mock_exec, \
             patch("src.analytics.trend_analyzer.CaseStore") as mock_case:

            mock_exec.return_value.list_all.return_value = executions
            mock_exec.return_value.close = MagicMock()
            mock_case.return_value.get.return_value = mock_case_obj
            mock_case.return_value.close = MagicMock()

            result = analyzer.failure_by_module(days=7)
            assert len(result) >= 1
            login_mod = [m for m in result if m["module"] == "登录模块"]
            assert len(login_mod) == 1
            assert login_mod[0]["failures"] == 2
            assert login_mod[0]["total"] == 3

    def test_plan_completion_stats_empty(self):
        """Returns empty list when no plans found."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        with patch("src.analytics.trend_analyzer.PlanStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = []
            mock_cls.return_value.close_connection = MagicMock()

            result = analyzer.plan_completion_stats(days=7)
            assert result == []

    def test_plan_completion_stats_with_data(self):
        """Returns plan statistics for recent plans."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        from datetime import datetime, timezone
        analyzer = TrendAnalyzer(db_path=":memory:")

        today = datetime.now(timezone.utc)
        plans = [
            {
                "plan_id": "PLAN-001",
                "plan_name": "Smoke",
                "total_cases": 10,
                "passed_cases": 8,
                "failed_cases": 2,
                "skipped_cases": 0,
                "status": "已完成",
                "last_run_at": today.isoformat(),
                "last_run_duration_ms": 5000,
            },
            {
                "plan_id": "PLAN-002",
                "plan_name": "Full",
                "total_cases": 0,
                "passed_cases": 0,
                "failed_cases": 0,
                "skipped_cases": 0,
                "status": "待执行",
                "last_run_at": "",
                "last_run_duration_ms": 0,
            },
        ]

        with patch("src.analytics.trend_analyzer.PlanStore") as mock_cls:
            mock_cls.return_value.list_all.return_value = plans
            mock_cls.return_value.close_connection = MagicMock()

            result = analyzer.plan_completion_stats(days=7)
            assert len(result) == 2
            assert result[0]["pass_rate"] == 80.0
            assert result[0]["duration_ms"] == 5000
            assert result[1]["pass_rate"] == 0.0

    def test_summary_integrates_all_metrics(self):
        """summary() returns a complete dashboard-ready dict."""
        from src.analytics.trend_analyzer import TrendAnalyzer
        analyzer = TrendAnalyzer(db_path=":memory:")

        with patch.object(analyzer, "daily_pass_rate", return_value=[
            {"date": "2026-05-20", "total": 5, "passed": 4, "failed": 1, "skipped": 0, "pass_rate": 80.0},
        ]), patch.object(analyzer, "defect_discovery_rate", return_value=[
            {"date": "2026-05-20", "count": 1, "critical": 0, "major": 1, "minor": 0},
        ]), patch.object(analyzer, "failure_by_module", return_value=[
            {"module": "login", "failures": 1, "total": 5, "fail_rate": 20.0},
        ]), patch.object(analyzer, "plan_completion_stats", return_value=[]):

            summary = analyzer.summary(days=30)
            assert summary["days"] == 30
            assert summary["total_executions"] == 5
            assert summary["total_defects"] == 1
            assert summary["avg_pass_rate"] == 80.0
            assert len(summary["pass_rate_trend"]) == 1
            assert len(summary["module_failures"]) == 1
