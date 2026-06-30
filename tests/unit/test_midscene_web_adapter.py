"""Tests for MidsceneWebAdapter."""
import sys
sys.path.insert(0, '.')
from src.adapters.midscene_web_adapter import MidsceneWebAdapter


def test_creation():
    adapter = MidsceneWebAdapter()
    assert adapter.platform == "web"
    assert adapter._bridge is None
    assert adapter._target_url == ""


def test_act_instant_unknown_action():
    adapter = MidsceneWebAdapter()
    result = adapter.act_instant("unknown_action", "target")
    assert "error" in result
    assert "Unknown action" in result["error"]


def test_get_page_info_fallback():
    adapter = MidsceneWebAdapter()
    adapter._target_url = "http://fallback.com"
    info = adapter.get_page_info()
    assert info["url"] == "http://fallback.com"
    assert info["title"] == ""


def test_act_returns_bool():
    adapter = MidsceneWebAdapter()
    result = adapter.act("scroll", "", "down")
    assert isinstance(result, bool)
