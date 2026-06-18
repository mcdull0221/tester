"""Tests for real-time test case designer."""
import pytest
from src.explorers.test_designer import TestDesigner as CaseDesigner


class TestCaseDesigner:
    def test_create_designer(self):
        designer = CaseDesigner(llm_api_key="test_key")
        assert designer is not None

    def test_design_case_from_snapshot(self):
        designer = CaseDesigner(llm_api_key="test")
        snapshot = {
            "page_type": "list",
            "page_title": "活动物料列表",
            "elements": [
                {"type": "button", "text": "创建活动物料"},
                {"type": "input", "text": "模板名称"},
            ],
            "suggested_actions": [
                {"action": "click", "target": "创建活动物料", "reason": "测试创建流程"},
            ],
        }
        cases = designer.design_cases_from_snapshot(snapshot)
        assert len(cases) > 0
        assert cases[0]["name"] != ""

    def test_designer_stores_results(self):
        designer = CaseDesigner(llm_api_key="test")
        designer.record_exploration_result("https://example.com/list", "click", "创建", True)
        assert len(designer.get_results_for_page("https://example.com/list")) == 1

    def test_design_case_with_requirement(self):
        designer = CaseDesigner(llm_api_key="test")
        snapshot = {
            "page_type": "form",
            "elements": [{"type": "input", "text": "网点名称"}],
            "suggested_actions": [{"action": "fill", "target": "网点名称", "value": "test"}],
        }
        requirement = {
            "content": "新增网点管理页面，包含代理商、区域、名称等字段",
            "functional_points": ["用户可以新增网点", "网点名称必填"],
        }
        cases = designer.design_cases_from_snapshot(snapshot, requirement=requirement)
        assert len(cases) > 0
        # Check that requirement_ref is populated
        assert any(c.get("requirement_ref") for c in cases)
