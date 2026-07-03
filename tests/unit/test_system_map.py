import pytest
from src.core.explorer.system_map import SystemMap, PageModule

def test_classify_url_by_rule():
    sm = SystemMap()
    result = sm.classify_url("https://example.com/order/list")
    assert result.name == "订单管理"
    assert result.source == "rule"

def test_classify_url_unknown():
    sm = SystemMap()
    result = sm.classify_url("https://example.com/unknown/path")
    assert result.source == "default"

def test_classify_url_unknown_with_vl():
    sm = SystemMap()
    sm.set_vl_callback(lambda url: "自定义模块")
    result = sm.classify_url("https://example.com/unknown/path")
    assert result.source == "vl"
    assert result.name == "自定义模块"

def test_update_from_page():
    sm = SystemMap()
    sm.update_from_page({"url": "https://example.com/order/list"})
    assert "订单管理" in sm.modules
    assert sm.modules["订单管理"].pages == ["https://example.com/order/list"]

def test_get_unexplored_modules():
    sm = SystemMap()
    sm.update_from_page({"url": "https://example.com/order/list"})
    sm.update_from_page({"url": "https://example.com/user/list"})
    unexplored = sm.get_unexplored_modules()
    assert len(unexplored) == 2
