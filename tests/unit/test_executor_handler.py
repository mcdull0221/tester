"""Tests for ExecutorHandler — POKB + VL hybrid execution."""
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
    """Test hybrid execution logic."""

    def test_initialization(self, handler):
        """Handler initializes with dependencies."""
        assert handler is not None

    def test_calculate_coverage_high(self, handler):
        """High coverage when selectors available."""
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
        coverage = handler.calculate_coverage(case, page_url="http://test.com")
        assert coverage == 1.0

    def test_calculate_coverage_low(self, handler):
        """Low coverage when no selectors available."""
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
        coverage = handler.calculate_coverage(case, page_url="http://test.com")
        assert coverage == 0.0

    def test_calculate_coverage_mixed(self, handler):
        """Mixed coverage with some selectors."""
        call_count = [0]
        def mock_get(**kwargs):
            call_count[0] += 1
            return "selector" if call_count[0] <= 1 else None
        handler._pokb.get_selector = mock_get

        case = TestCase(
            sub_function="设备管理",
            test_item="新增设备",
            priority="P0",
            preconditions="已登录",
            test_steps=[
                TestStep(step=1, action="操作1", selector_hint="元素1"),
                TestStep(step=2, action="操作2", selector_hint="元素2"),
            ],
        )
        coverage = handler.calculate_coverage(case, page_url="http://test.com")
        assert coverage == 0.5

    def test_calculate_coverage_empty(self, handler):
        """Coverage is 0 for empty steps."""
        case = TestCase(
            sub_function="设备管理",
            test_item="测试",
            priority="P0",
            preconditions="已登录",
            test_steps=[],
        )
        coverage = handler.calculate_coverage(case)
        assert coverage == 0.0

    def test_extract_click_text(self, handler):
        """Extract clickable text from action."""
        assert handler._extract_click_text("点击登录按钮") == "登录"
        assert handler._extract_click_text("点击提交") == "提交"
        assert handler._extract_click_text("选择设备类型") == "设备类型"
        assert handler._extract_click_text("普通操作") == ""
