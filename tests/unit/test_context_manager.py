"""Tests for ContextManager — Agent working memory."""
import pytest
from src.agents.context_manager import ContextManager, PageState


class TestContextManager:
    """Test Agent context management."""

    def test_initial_state(self):
        """Context starts empty."""
        ctx = ContextManager()
        assert ctx.current_page is None
        assert ctx.page_graph == {}
        assert ctx.element_cache == {}
        assert ctx.execution_history == []

    def test_set_current_page(self):
        """Set current page state."""
        ctx = ContextManager()
        page = PageState(
            url="https://example.com/device",
            title="设备中心",
            elements=["新增按钮", "搜索框"]
        )
        ctx.set_current_page(page)
        assert ctx.current_page is not None
        assert ctx.current_page.url == "https://example.com/device"

    def test_add_page_transition(self):
        """Record page transition."""
        ctx = ContextManager()
        ctx.add_page_transition("主页", "新增弹窗", "点击新增按钮")
        assert "主页" in ctx.page_graph
        assert ctx.page_graph["主页"][0]["target"] == "新增弹窗"

    def test_cache_element(self):
        """Cache an element selector."""
        ctx = ContextManager()
        ctx.cache_element("提交按钮", "button:has-text('提交')")
        assert ctx.element_cache["提交按钮"] == "button:has-text('提交')"

    def test_add_execution_record(self):
        """Add execution record to history."""
        ctx = ContextManager()
        ctx.add_execution_record(
            step_no=1,
            action="点击登录按钮",
            result="通过",
            selector="button:has-text('登录')"
        )
        assert len(ctx.execution_history) == 1
        assert ctx.execution_history[0]["result"] == "通过"

    def test_get_summary(self):
        """Get exploration summary."""
        ctx = ContextManager()
        ctx.set_current_page(PageState(url="http://a.com", title="A"))
        ctx.add_page_transition("A", "B", "click")
        ctx.cache_element("btn", "button")
        ctx.add_execution_record(step_no=1, action="x", result="pass")

        summary = ctx.get_summary()
        assert summary["pages_visited"] == 2
        assert summary["transitions"] == 1
        assert summary["cached_elements"] == 1
        assert summary["execution_steps"] == 1

    def test_clear(self):
        """Clear all context."""
        ctx = ContextManager()
        ctx.set_current_page(PageState(url="http://a.com"))
        ctx.add_page_transition("A", "B", "click")
        ctx.cache_element("btn", "button")
        ctx.add_execution_record(step_no=1, action="x", result="pass")

        ctx.clear()
        assert ctx.current_page is None
        assert ctx.page_graph == {}
        assert ctx.element_cache == {}
        assert ctx.execution_history == []
