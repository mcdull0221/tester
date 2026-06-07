"""Tests for cron scheduler engine and parse_cron function."""

import pytest
from unittest.mock import MagicMock, patch
from datetime import datetime

from src.engines.cron_scheduler import parse_cron, CronScheduler


class TestParseCron:
    """Tests for the 5-field cron expression parser."""

    def test_parse_wildcard_matches_always(self):
        """* * * * * matches every minute."""
        assert parse_cron("* * * * *") is True

    def test_parse_invalid_field_count(self):
        """Expressions with != 5 fields return False."""
        assert parse_cron("") is False
        assert parse_cron("* * * *") is False
        assert parse_cron("* * * * * *") is False

    def test_parse_exact_minute_match(self, monkeypatch):
        """Exact minute value matches when current minute equals it."""
        import src.engines.cron_scheduler as mod

        class MockNow:
            @staticmethod
            def now():
                return datetime(2026, 5, 22, 9, 30, 0)

        monkeypatch.setattr(mod, "datetime", MockNow)
        # 30 * * * * matches at minute 30
        assert parse_cron("30 * * * *") is True
        # 31 * * * * does not match at minute 30
        assert parse_cron("31 * * * *") is False

    def test_parse_range(self, monkeypatch):
        """Range a-b matches when current value is in range."""
        import src.engines.cron_scheduler as mod

        class MockNow:
            @staticmethod
            def now():
                return datetime(2026, 5, 22, 10, 0, 0)  # hour=10

        monkeypatch.setattr(mod, "datetime", MockNow)
        # Hour 9-17 matches at hour 10
        assert parse_cron("0 9-17 * * *") is True
        # Hour 20-23 does not match at hour 10
        assert parse_cron("0 20-23 * * *") is False

    def test_parse_comma_separated(self, monkeypatch):
        """Comma-separated values match if any equals current."""
        import src.engines.cron_scheduler as mod

        class MockNow:
            @staticmethod
            def now():
                # May 18, 2026 = Monday (weekday=0)
                return datetime(2026, 5, 18, 9, 0, 0)

        monkeypatch.setattr(mod, "datetime", MockNow)
        # DOW 0,3 = Monday,Thursday → matches Monday
        assert parse_cron("0 9 * * 0,3") is True
        # DOW 2,4 = Wednesday,Friday → doesn't match Monday
        assert parse_cron("0 9 * * 2,4") is False

    def test_parse_step(self, monkeypatch):
        """Step /n matches when current_val % n == 0."""
        import src.engines.cron_scheduler as mod

        class MockNow:
            @staticmethod
            def now():
                return datetime(2026, 5, 22, 9, 0, 0)  # minute=0

        monkeypatch.setattr(mod, "datetime", MockNow)
        # */5 matches minute 0
        assert parse_cron("*/5 * * * *") is True

        class MockNow2:
            @staticmethod
            def now():
                return datetime(2026, 5, 22, 9, 3, 0)  # minute=3

        monkeypatch.setattr(mod, "datetime", MockNow2)
        # */5 does NOT match minute 3
        assert parse_cron("*/5 * * * *") is False

    def test_parse_range_with_step(self, monkeypatch):
        """Range with step — note: combined range/step like 9-17/2 not supported yet."""
        import src.engines.cron_scheduler as mod

        class MockNow:
            @staticmethod
            def now():
                return datetime(2026, 5, 22, 9, 0, 0)  # hour=9

        monkeypatch.setattr(mod, "datetime", MockNow)
        # Simple range: 9-17 matches hour 9
        assert parse_cron("0 9-17 * * *") is True

        class MockNow2:
            @staticmethod
            def now():
                return datetime(2026, 5, 22, 20, 0, 0)  # hour=20

        monkeypatch.setattr(mod, "datetime", MockNow2)
        # Hour 20 not in 9-17
        assert parse_cron("0 9-17 * * *") is False

    def test_parse_every_weekday_morning(self, monkeypatch):
        """Common pattern: 0 9 * * 1-5 at 9am on a weekday."""
        import src.engines.cron_scheduler as mod

        class MockWeekday:
            @staticmethod
            def now():
                # Thursday May 21, 2026 (weekday 3) at 9:00
                return datetime(2026, 5, 21, 9, 0, 0)

        monkeypatch.setattr(mod, "datetime", MockWeekday)
        assert parse_cron("0 9 * * 1-5") is True

    def test_parse_exception_handling(self):
        """Malformed expressions return False, don't crash."""
        assert parse_cron("abc def ghi jkl mno") is False
        assert parse_cron("*/a * * * *") is False


class TestCronScheduler:
    """Tests for the CronScheduler class."""

    def test_init_defaults(self):
        scheduler = CronScheduler()
        assert scheduler._poll_interval == 60
        assert scheduler._max_workers == 2
        assert scheduler._headless is True
        assert scheduler.is_running is False

    def test_init_custom(self):
        scheduler = CronScheduler(
            db_path=":memory:",
            poll_interval=30,
            max_workers=4,
            headless=False,
        )
        assert scheduler._poll_interval == 30
        assert scheduler._max_workers == 4
        assert scheduler._headless is False

    def test_start_and_stop(self):
        """Scheduler starts and stops cleanly."""
        scheduler = CronScheduler(db_path=":memory:", poll_interval=9999)
        scheduler.start()
        assert scheduler.is_running is True
        scheduler.stop()
        assert scheduler.is_running is False

    def test_double_start_handled(self):
        """Starting twice is safe."""
        scheduler = CronScheduler(db_path=":memory:", poll_interval=9999)
        scheduler.start()
        scheduler.start()  # Should log warning, not crash
        scheduler.stop()

    def test_tick_with_no_cron_plans(self):
        """_tick handles empty plan list gracefully."""
        scheduler = CronScheduler(db_path=":memory:", poll_interval=9999)
        with patch("src.storage.plan_store.PlanStore") as mock_store_cls:
            mock_store = MagicMock()
            mock_store.list_all.return_value = []
            mock_store_cls.return_value = mock_store
            scheduler._tick()  # Should complete without error

    def test_tick_skips_non_pending_plans(self):
        """_tick only considers plans with status 待执行."""
        scheduler = CronScheduler(db_path=":memory:")
        with patch("src.storage.plan_store.PlanStore") as mock_store_cls:
            mock_store = MagicMock()
            mock_store.list_all.return_value = [
                {
                    "plan_id": "PLAN-001",
                    "cron_expression": "*/5 * * * *",
                    "status": "已完成",
                    "next_run_at": "",
                },
            ]
            mock_store_cls.return_value = mock_store
            scheduler._tick()  # Should skip because status is 已完成
            mock_store.update.assert_not_called()

    def test_tick_skips_future_next_run(self):
        """_tick skips plans whose next_run_at is in the future."""
        from datetime import timedelta
        scheduler = CronScheduler(db_path=":memory:")
        future = (datetime.now() + timedelta(hours=1)).isoformat()
        with patch("src.storage.plan_store.PlanStore") as mock_store_cls:
            mock_store = MagicMock()
            mock_store.list_all.return_value = [
                {
                    "plan_id": "PLAN-001",
                    "cron_expression": "*/5 * * * *",
                    "status": "待执行",
                    "next_run_at": future,
                },
            ]
            mock_store_cls.return_value = mock_store
            scheduler._tick()
            mock_store.update.assert_not_called()

    def test_execute_plan_safe_on_error(self):
        """_execute_plan catches exceptions, doesn't crash the loop."""
        scheduler = CronScheduler(db_path=":memory:")
        mock_store = MagicMock()
        mock_store.get.return_value = None  # Plan not found
        scheduler._execute_plan("PLAN-001", mock_store)  # Should return quietly

    def test_execute_plan_with_valid_plan(self):
        """_execute_plan runs a valid plan through ExecutionScheduler."""
        scheduler = CronScheduler(db_path=":memory:", max_workers=1, headless=True)
        mock_store = MagicMock()
        mock_store.get.return_value = {
            "plan_id": "PLAN-001",
            "plan_name": "Test Plan",
            "case_ids": ["TC-001"],
        }
        with patch("src.engines.execution_scheduler.ExecutionScheduler") as mock_exec_cls:
            mock_exec = MagicMock()
            mock_exec.run_plan.return_value = MagicMock(
                passed=1, failed=0, skipped=0, duration_ms=100
            )
            mock_exec_cls.return_value = mock_exec

            scheduler._execute_plan("PLAN-001", mock_store)

            mock_store.update.assert_called_once()
            mock_exec.run_plan.assert_called_once_with("PLAN-001")
