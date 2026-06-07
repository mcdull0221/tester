"""Unit tests for ExecutionScheduler — concurrent test execution."""

import pytest
from unittest.mock import patch, MagicMock
from src.engines.execution_scheduler import (
    ExecutionScheduler,
    PlanExecutionSummary,
)


class TestPlanExecutionSummary:
    """Tests for the PlanExecutionSummary dataclass."""

    def test_pass_rate_all_pass(self):
        summary = PlanExecutionSummary(
            plan_id="PLAN-001",
            plan_name="Test",
            total=10, passed=10, failed=0, skipped=0,
            duration_ms=5000, session_id="S-1",
        )
        assert summary.pass_rate == 100.0

    def test_pass_rate_half_pass(self):
        summary = PlanExecutionSummary(
            plan_id="PLAN-001",
            plan_name="Test",
            total=10, passed=5, failed=5, skipped=0,
            duration_ms=5000, session_id="S-1",
        )
        assert summary.pass_rate == 50.0

    def test_pass_rate_zero_total(self):
        summary = PlanExecutionSummary(
            plan_id="PLAN-001",
            plan_name="Test",
            total=0, passed=0, failed=0, skipped=0,
            duration_ms=0, session_id="S-1",
        )
        assert summary.pass_rate == 0.0


class TestExecutionScheduler:
    """Tests for ExecutionScheduler initialization and configuration."""

    def test_init_default_workers(self):
        scheduler = ExecutionScheduler(max_workers=2)
        assert scheduler._max_workers == 2
        scheduler.close()

    def test_init_custom_workers(self):
        scheduler = ExecutionScheduler(max_workers=4, headless=False)
        assert scheduler._max_workers == 4
        assert not scheduler._headless
        scheduler.close()

    def test_run_plan_not_found(self):
        """When plan doesn't exist, returns empty summary."""
        scheduler = ExecutionScheduler(
            max_workers=1, db_path=":memory:"
        )
        summary = scheduler.run_plan("PLAN-NONEXISTENT")
        assert summary.total == 0
        assert summary.passed == 0
        scheduler.close()

    def test_run_cases_empty(self):
        """When case list is empty, returns empty summary."""
        scheduler = ExecutionScheduler(
            max_workers=1, db_path=":memory:"
        )
        summary = scheduler.run_cases([])
        assert summary.total == 0
        scheduler.close()

    def test_on_case_done_callback(self):
        """on_case_done callback is accepted in constructor."""
        calls = []
        def callback(case_id, result, duration):
            calls.append((case_id, result, duration))
        scheduler = ExecutionScheduler(
            max_workers=1,
            db_path=":memory:",
            on_case_done=callback,
        )
        assert scheduler._on_case_done is not None
        scheduler.close()

    def test_viewport_config(self):
        scheduler = ExecutionScheduler(
            viewport_width=1280,
            viewport_height=720,
        )
        assert scheduler._viewport_width == 1280
        assert scheduler._viewport_height == 720
        scheduler.close()

    def test_screenshot_dir_config(self):
        scheduler = ExecutionScheduler(
            screenshot_dir="custom/screenshots",
        )
        assert scheduler._screenshot_dir == "custom/screenshots"
        scheduler.close()

    def test_pokb_path_config(self):
        scheduler = ExecutionScheduler(
            pokb_path="custom/pokb.db",
        )
        assert scheduler._pokb_path == "custom/pokb.db"
        scheduler.close()

    def test_close_is_noop(self):
        """close() is a no-op — all resources are per-worker."""
        scheduler = ExecutionScheduler(max_workers=1)
        scheduler.close()  # should not raise

    def test_lock_initialized(self):
        scheduler = ExecutionScheduler(max_workers=1)
        assert scheduler._lock is not None
        scheduler.close()


class TestExecutionSchedulerRunnerType:
    """Tests for runner_type branching (pokb / midscene / auto)."""

    def test_default_runner_type_is_pokb(self):
        scheduler = ExecutionScheduler(max_workers=1, db_path=":memory:")
        assert scheduler._runner_type == "pokb"
        scheduler.close()

    def test_runner_type_pokb(self):
        scheduler = ExecutionScheduler(max_workers=1, runner_type="pokb", db_path=":memory:")
        assert scheduler._runner_type == "pokb"
        scheduler.close()

    def test_runner_type_midscene(self):
        scheduler = ExecutionScheduler(max_workers=1, runner_type="midscene", db_path=":memory:")
        assert scheduler._runner_type == "midscene"
        scheduler.close()

    def test_runner_type_auto(self):
        scheduler = ExecutionScheduler(max_workers=1, runner_type="auto", db_path=":memory:")
        assert scheduler._runner_type == "auto"
        scheduler.close()

    def test_midscene_config_accepted(self):
        mc = {"enabled": False, "model_name": "test", "api_key": ""}
        scheduler = ExecutionScheduler(
            max_workers=1, runner_type="midscene",
            db_path=":memory:", midscene_config=mc,
        )
        assert scheduler._midscene_config == mc
        scheduler.close()

    def test_midscene_config_none_by_default(self):
        scheduler = ExecutionScheduler(max_workers=1, db_path=":memory:")
        assert scheduler._midscene_config is None
        scheduler.close()
