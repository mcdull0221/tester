"""Tests for ExecutorHandler — test case execution with smart mode selection."""
import pytest
from unittest.mock import MagicMock
from src.storage.case_model import TestCase, TestStep


@pytest.fixture
def handler():
    from src.agents.executor_handler import ExecutorHandler

    case_store = MagicMock()
    pokb = MagicMock()
    execution_store = MagicMock()

    return ExecutorHandler(
        agent=MagicMock(),
        case_store=case_store,
        pokb=pokb,
        execution_store=execution_store,
    )


class TestExecutorHandler:
    """Test execution mode logic."""

    def test_initialization(self, handler):
        """Handler initializes with dependencies."""
        assert handler is not None

    def test_select_runner_pokb_high_coverage(self, handler):
        """Select POKB runner when coverage > 80%."""
        handler._pokb.get_selector = MagicMock(return_value="button:has-text('提交')")
        case = TestCase(
            sub_function="设备管理",
            test_item="新增设备",
            priority="P0",
            preconditions="已登录",
            test_steps=[
                TestStep(step=1, action="点击提交按钮", selector_hint="提交按钮"),
                TestStep(step=2, action="点击取消按钮", selector_hint="取消按钮"),
            ],
        )
        mode = handler.select_runner_mode(case)
        assert mode == "pokb"

    def test_select_runner_low_coverage(self, handler):
        """Select VL runner when coverage < 50%."""
        handler._pokb.get_selector = MagicMock(return_value=None)
        case = TestCase(
            sub_function="设备管理",
            test_item="新增设备",
            priority="P0",
            preconditions="已登录",
            test_steps=[
                TestStep(step=1, action="点击提交按钮", selector_hint="提交按钮"),
                TestStep(step=2, action="点击取消按钮", selector_hint="取消按钮"),
            ],
        )
        mode = handler.select_runner_mode(case)
        assert mode == "vl"

    def test_select_runner_medium_coverage(self, handler):
        """Select VL runner when coverage 50-80%."""
        call_count = [0]
        def mock_get_selector(**kwargs):
            call_count[0] += 1
            return "selector" if call_count[0] <= 1 else None

        handler._pokb.get_selector = mock_get_selector
        case = TestCase(
            sub_function="设备管理",
            test_item="新增设备",
            priority="P0",
            preconditions="已登录",
            test_steps=[
                TestStep(step=1, action="点击提交按钮", selector_hint="提交按钮"),
                TestStep(step=2, action="点击取消按钮", selector_hint="取消按钮"),
            ],
        )
        mode = handler.select_runner_mode(case)
        assert mode == "vl"

    def test_calculate_coverage(self, handler):
        """Calculate POKB coverage for a case."""
        handler._pokb.get_selector = MagicMock(return_value="selector")
        case = TestCase(
            sub_function="设备管理",
            test_item="测试",
            priority="P0",
            preconditions="已登录",
            test_steps=[
                TestStep(step=1, action="操作1", selector_hint="元素1"),
                TestStep(step=2, action="操作2", selector_hint="元素2"),
            ],
        )
        coverage = handler.calculate_coverage(case)
        assert coverage == 1.0  # Both steps have selectors

    def test_calculate_coverage_empty(self, handler):
        """Coverage is 0 for case with no steps."""
        case = TestCase(
            sub_function="设备管理",
            test_item="测试",
            priority="P0",
            preconditions="已登录",
            test_steps=[],
        )
        coverage = handler.calculate_coverage(case)
        assert coverage == 0.0
