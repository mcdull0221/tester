"""Tests for exploration strategies (aiAct-driven, returns strings)."""
import sys
sys.path.insert(0, '.')
from src.core.explorer.strategies import DeepStrategy, BroadStrategy, BoundaryStrategy


def test_deep_list_page():
    s = DeepStrategy()
    info = {"page_type": "list_page", "page_summary": "营销活动列表"}
    r = s.decide(info, set(), set(), 0, "/test/list")
    assert isinstance(r, str)
    assert "查看" in r or "详情" in r


def test_deep_detail_page():
    s = DeepStrategy()
    info = {
        "page_type": "detail_page",
        "page_summary": "活动详情信息",
        "key_elements": [
            {"text": "基础信息", "type": "tab"},
            {"text": "操作记录", "type": "tab"},
            {"text": "编辑", "type": "button"},
        ],
    }
    r = s.decide(info, set(), set(), 1, "/test/detail/43")
    assert isinstance(r, str)
    assert "基础信息" in r or "操作记录" in r or "编辑" in r


def test_deep_form_page():
    s = DeepStrategy()
    info = {"page_type": "form_page", "page_summary": "创建营销活动表单"}
    r = s.decide(info, set(), set(), 0, "/test/create")
    assert isinstance(r, str)
    assert "输入" in r or "表单" in r


def test_deep_goes_back_after_max_steps():
    s = DeepStrategy()
    s._max_steps_per_page = 2
    info = {"page_type": "detail_page", "page_summary": "活动详情"}
    s.decide(info, set(), set(), 0, "/test/detail/43")
    s.decide(info, set(), set(), 1, "/test/detail/43")
    r = s.decide(info, set(), set(), 2, "/test/detail/43")
    assert isinstance(r, str)
    assert "后退" in r


def test_broad_returns_instruction():
    s = BroadStrategy()
    info = {
        "page_type": "list_page",
        "page_summary": "test",
        "key_elements": [
            {"text": "订单管理", "type": "menu item"},
            {"text": "用户管理", "type": "menu item"},
            {"text": "新增", "type": "button"},
        ],
    }
    r = s.decide(info, set(), set(), 0, "/test")
    assert isinstance(r, str)
    assert "订单" in r or "用户" in r or "新增" in r


def test_broad_with_visited():
    s = BroadStrategy()
    info = {
        "page_type": "list_page",
        "key_elements": [
            {"text": "订单管理", "type": "menu item"},
            {"text": "用户管理", "type": "menu item"},
            {"text": "角色管理", "type": "menu item"},
        ],
    }
    r = s.decide(info, set(), set(), 0, "/test")
    assert isinstance(r, str)
    # Should return one of the menu items
    assert any(kw in r for kw in ["订单", "用户", "角色"])


def test_boundary_returns_instruction():
    s = BoundaryStrategy()
    info = {"page_type": "form_page"}
    r = s.decide(info, set(), set(), 0, "/test")
    assert isinstance(r, str)
    assert "边界" in r


def test_boundary_cycles_values():
    s = BoundaryStrategy()
    info = {"page_type": "form_page"}
    r0 = s.decide(info, set(), set(), 0, "/test")
    r1 = s.decide(info, set(), set(), 1, "/test")
    assert r0 != r1
