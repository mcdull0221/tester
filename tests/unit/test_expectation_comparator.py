"""Test ExpectationComparator."""
from src.core.comparison.expectation_comparator import ExpectationComparator


def test_compare_identical():
    comp = ExpectationComparator()
    result = comp.compare(
        expected={"text": "提交按钮", "role": "button"},
        actual={"text": "提交按钮", "role": "button"},
    )
    assert result["is_match"] is True
    assert len(result["gaps"]) == 0


def test_compare_missing_element():
    comp = ExpectationComparator()
    result = comp.compare(
        expected={"text": "提交按钮", "role": "button"},
        actual={"text": "取消按钮", "role": "button"},
    )
    assert result["is_match"] is False
    assert any(g["type"] == "wrong_text" for g in result["gaps"])


def test_compare_ignores_dynamic_content():
    comp = ExpectationComparator()
    result = comp.compare(
        expected={"text": "订单号：12345"},
        actual={"text": "订单号：67890"},
    )
    assert result["is_match"] is True
    assert len(result["gaps"]) == 0
    assert len(result["ignored_fields"]) > 0


def test_compare_layout_issue():
    comp = ExpectationComparator()
    result = comp.compare(
        expected={"bbox": (100, 100, 200, 200)},
        actual={"bbox": (100, 100, 500, 200)},  # Width differs > threshold
    )
    assert result["is_match"] is False
    assert any(g["type"] == "layout_issue" for g in result["gaps"])