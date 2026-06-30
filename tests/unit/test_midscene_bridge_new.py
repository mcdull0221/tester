"""Tests for MidsceneBridge new endpoints (go_back, get_page_info)."""
import sys
sys.path.insert(0, '.')
from src.drivers.midscene_bridge import MidsceneBridge


def test_go_back_method_exists():
    bridge = MidsceneBridge.__new__(MidsceneBridge)
    assert callable(getattr(bridge, 'go_back', None))


def test_get_page_info_method_exists():
    bridge = MidsceneBridge.__new__(MidsceneBridge)
    assert callable(getattr(bridge, 'get_page_info', None))


def test_bridge_has_all_expected_methods():
    bridge = MidsceneBridge.__new__(MidsceneBridge)
    required = ['tap', 'input', 'scroll', 'act', 'query', 'assert_',
                'navigate', 'go_back', 'get_page_info', 'screenshot',
                'launch', 'stop']
    for method in required:
        assert hasattr(bridge, method), f"Missing method: {method}"
