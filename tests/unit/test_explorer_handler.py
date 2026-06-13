"""Tests for ExplorerHandler — autonomous page exploration."""
import pytest
import tempfile
import os
from unittest.mock import MagicMock, patch
from src.agents.context_manager import ContextManager, PageState


@pytest.fixture
def temp_db():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        yield db_path


@pytest.fixture
def handler(temp_db):
    from src.agents.explorer_handler import ExplorerHandler
    from src.storage.exploration_store import ExplorationStore

    exploration_store = ExplorationStore(db_path=temp_db)

    agent = MagicMock()
    agent._pokb = MagicMock()
    agent._rag_engine = MagicMock()

    h = ExplorerHandler(
        agent=agent,
        pokb=MagicMock(),
        rag_engine=MagicMock(),
        exploration_store=exploration_store,
    )
    yield h
    exploration_store._conn.close()


class TestExplorerHandler:
    """Test exploration mode logic."""

    def test_initialization(self, handler):
        """Handler initializes with dependencies."""
        assert handler is not None
        assert handler._exploration_store is not None

    def test_discover_elements(self, handler):
        """Discover interactive elements from page state."""
        page = PageState(
            url="http://example.com/device",
            title="设备中心",
            elements=["新增按钮", "搜索框", "编辑按钮"]
        )
        elements = handler.discover_elements(page)
        assert len(elements) == 3
        assert "新增按钮" in [e["name"] for e in elements]

    def test_build_page_graph(self, handler):
        """Build page transition graph."""
        ctx = ContextManager()
        handler._context = ctx

        handler.record_transition("主页", "新增弹窗", "点击新增按钮")
        handler.record_transition("主页", "编辑弹窗", "点击编辑按钮")

        graph = handler.get_page_graph()
        assert "主页" in graph
        assert len(graph["主页"]) == 2

    def test_save_report(self, handler):
        """Save exploration report to store."""
        report_id = handler.save_report(
            module_name="设备中心",
            url="http://example.com/device",
            page_graph='{"主页": []}',
            test_points='[{"id": "TP-1"}]',
            suggested_cases='[{"test_item": "新增设备"}]',
            pokb_updates='[]'
        )
        assert report_id is not None
        assert report_id > 0

    def test_calculate_pokb_coverage(self, handler):
        """Calculate POKB coverage for a set of steps."""
        def mock_get_selector(**kwargs):
            hint = kwargs.get("element_name", "")
            if hint in ("提交按钮", "搜索框"):
                return "button:has-text('提交')"
            return None

        handler._pokb.get_selector = MagicMock(side_effect=mock_get_selector)
        steps = [
            {"selector_hint": "提交按钮"},
            {"selector_hint": "搜索框"},
            {"selector_hint": "未知元素"},
        ]
        coverage = handler.calculate_pokb_coverage(steps)
        assert coverage == 2 / 3  # 2 out of 3 have selectors

    def test_infer_element_type(self, handler):
        """Infer element type from name."""
        assert handler._infer_element_type("提交按钮") == "button"
        assert handler._infer_element_type("搜索输入框") == "input"
        assert handler._infer_element_type("跳转链接") == "link"
        assert handler._infer_element_type("下拉选择框") == "select"
