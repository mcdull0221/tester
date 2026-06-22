"""Test explorer engine skeleton classes."""
from src.core.explorer.vision_explorer import VisionExplorer
from src.core.explorer.action_executor import ActionExecutor
from src.core.explorer.test_designer import TestDesigner
from src.core.explorer.site_mapper import SiteMapper


def test_vision_explorer_creation():
    ve = VisionExplorer()
    assert ve is not None


def test_vision_explorer_analyze():
    ve = VisionExplorer()
    result = ve.analyze(b"fake_screenshot")
    assert "page_type" in result
    assert "component_tags" in result


def test_action_executor_creation():
    ae = ActionExecutor()
    assert ae is not None


def test_action_executor_execute():
    ae = ActionExecutor()
    result = ae.execute({"action": "tap", "target": "button"})
    assert result["success"] is True


def test_test_designer_creation():
    td = TestDesigner()
    assert td is not None


def test_test_designer_design():
    td = TestDesigner()
    cases = td.design_from_analysis({"page_type": "form_page", "component_tags": ["submit_button"]})
    assert isinstance(cases, list)


def test_site_mapper_creation():
    sm = SiteMapper()
    assert sm is not None


def test_site_mapper_record_page():
    sm = SiteMapper()
    sm.record_page("https://example.com", "Example Page")
    pages = sm.get_pages()
    assert len(pages) == 1
    assert pages[0]["url"] == "https://example.com"
