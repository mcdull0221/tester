"""Test core data structures."""
from src.core.models import Element, StructuredAnalysis


def test_element_creation():
    el = Element(
        id="el_1",
        role="button",
        text="提交",
        bbox=(100, 200, 200, 240),
        raw={"tag": "button"},
        platform="web",
        confidence=0.95,
    )
    assert el.id == "el_1"
    assert el.role == "button"
    assert el.bbox == (100, 200, 200, 240)


def test_structured_analysis_creation():
    analysis = StructuredAnalysis(
        page_type="form_page",
        component_tags=["search_bar", "submit_button"],
        action_tags=["tap_button", "input_text"],
        gap_category="no_response",
        page_summary="这是一个表单页面",
        elements_description="包含搜索框和提交按钮",
        gap_description="点击提交按钮后无响应",
    )
    assert analysis.page_type == "form_page"
    assert "search_bar" in analysis.component_tags
    assert analysis.gap_category == "no_response"


def test_structured_analysis_fingerprint():
    analysis = StructuredAnalysis(
        page_type="form_page",
        component_tags=["submit_button"],
        action_tags=["tap_button"],
        gap_category="no_response",
        page_summary="",
        elements_description="",
        gap_description="点击提交按钮后无响应",
    )
    fp = analysis.fingerprint("https://example.com/form")
    assert len(fp) == 16
    assert fp.isalnum()
    fp2 = analysis.fingerprint("https://example.com/form")
    assert fp == fp2
