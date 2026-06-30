"""Tests for TestCaseDesigner."""
import sys
sys.path.insert(0, '.')
from src.core.explorer.test_case_designer import TestCaseDesigner


def test_list_page_generates_cases():
    designer = TestCaseDesigner()
    elements = [
        {"id": 1, "type": "input", "text": "活动名称", "location": "top-center", "context": "搜索"},
        {"id": 2, "type": "button", "text": "搜索", "location": "top-center-right", "context": "搜索按钮"},
        {"id": 3, "type": "button", "text": "重置", "location": "top-center-right", "context": "重置"},
        {"id": 4, "type": "button", "text": "创建营销活动", "location": "center-left", "context": "创建"},
        {"id": 5, "type": "link", "text": "查看", "location": "center-right", "context": "查看第一行"},
        {"id": 6, "type": "pagination", "text": "2", "location": "bottom-center", "context": "第二页"},
    ]
    cases = designer.generate_from_elements(
        "/operation/activityMarketing/list", "list_page", "营销活动列表", elements
    )
    assert len(cases) >= 3, f"Expected >= 3 cases, got {len(cases)}"
    names = [c["name"] for c in cases]
    assert any("查看" in n for n in names), "Should generate view detail case"
    assert any("搜索" in n for n in names), "Should generate search case"
    assert any("翻页" in n for n in names), "Should generate pagination case"
    for c in cases:
        assert "name" in c
        assert "priority" in c
        assert "steps" in c
        assert len(c["steps"]) >= 1


def test_form_page_generates_cases():
    designer = TestCaseDesigner()
    elements = [
        {"id": 1, "type": "input", "text": "活动名称", "location": "center", "context": "表单输入"},
        {"id": 2, "type": "input", "text": "活动类型", "location": "center", "context": "表单输入"},
        {"id": 3, "type": "button", "text": "提交", "location": "bottom-right", "context": "提交按钮"},
    ]
    cases = designer.generate_from_elements(
        "/operation/activityMarketing/create", "form_page", "创建营销活动", elements
    )
    assert len(cases) >= 2, f"Expected >= 2 cases, got {len(cases)}"
    names = [c["name"] for c in cases]
    assert any("提交" in n for n in names), "Should generate submit case"
    assert any("校验" in n for n in names), "Should generate validation case"


def test_empty_elements_returns_empty():
    designer = TestCaseDesigner()
    cases = designer.generate_from_elements("/test", "list_page", "empty", [])
    assert cases == []


def test_priority_levels():
    designer = TestCaseDesigner()
    elements = [
        {"id": 1, "type": "link", "text": "查看", "location": "center-right", "context": "查看"},
        {"id": 2, "type": "input", "text": "搜索框", "location": "top-center", "context": "搜索"},
        {"id": 3, "type": "button", "text": "搜索", "location": "top-right", "context": "搜索"},
        {"id": 4, "type": "button", "text": "重置", "location": "top-right", "context": "重置"},
    ]
    cases = designer.generate_from_elements("/test", "list_page", "test", elements)
    priorities = [c["priority"] for c in cases]
    assert "P0" in priorities, "Should have P0 cases"
    assert "P1" in priorities or "P2" in priorities, "Should have P1/P2 cases"
