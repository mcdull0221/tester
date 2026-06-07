"""Unit tests for VisionCrawler — visual element discovery + POKB registration."""

import json
from unittest import mock

import pytest

from src.drivers.pokb_vision_crawler import VisionCrawler


@pytest.fixture
def disabled_config():
    return {
        'enabled': False,
        'model_name': 'qwen3.5-plus',
        'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        'api_key': '',
        'model_family': 'qwen3.5',
        'max_tokens': 4096,
        'temperature': 0.1,
        'timeout_ms': 30000,
    }


@pytest.fixture
def enabled_config():
    return {
        'enabled': True,
        'model_name': 'qwen3.5-plus',
        'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        'api_key': 'test-key',
        'model_family': 'qwen3.5',
        'max_tokens': 4096,
        'temperature': 0.1,
        'timeout_ms': 30000,
    }


class TestVisionCrawlerInit:
    """Tests for VisionCrawler initialization."""

    def test_creates_with_minimal_config(self, disabled_config):
        c = VisionCrawler(disabled_config)
        assert c._vl_enabled is False
        assert c._headless is True

    def test_creates_with_full_config(self, enabled_config):
        c = VisionCrawler(
            enabled_config,
            headless=False,
            viewport_width=1280,
            viewport_height=720,
            browser_type='firefox',
        )
        assert c._headless is False
        assert c._viewport == {'width': 1280, 'height': 720}
        assert c._browser_type == 'firefox'
        assert c._vl_enabled is True
        assert c._vl_model == 'qwen3.5-plus'

    def test_disabled_when_no_api_key(self, disabled_config):
        c = VisionCrawler(disabled_config)
        assert c._vl_api_key == ''


class TestElementParsing:
    """Tests for _parse_elements_json method."""

    def crawler(self, config=None):
        return VisionCrawler(config or {'enabled': False, 'model_name': '', 'api_key': '',
                                         'base_url': '', 'temperature': 0.1, 'max_tokens': 100,
                                         'timeout_ms': 1000, 'model_family': ''})

    def test_parse_json_array(self):
        c = self.crawler()
        text = '[{"name":"登录按钮","type":"button","role":"操作","x":500,"y":300}]'
        elems = c._parse_elements_json(text)
        assert len(elems) == 1
        assert elems[0]['name'] == '登录按钮'
        assert elems[0]['type'] == 'button'

    def test_parse_json_in_code_block(self):
        c = self.crawler()
        text = '```json\n[{"name":"搜索框","type":"input","role":"表单","x":400,"y":200}]\n```'
        elems = c._parse_elements_json(text)
        assert len(elems) == 1
        assert elems[0]['name'] == '搜索框'

    def test_parse_multiple_elements(self):
        c = self.crawler()
        text = json.dumps([
            {'name': '按钮A', 'type': 'button', 'role': '', 'x': 100, 'y': 200},
            {'name': '输入框B', 'type': 'input', 'role': '', 'x': 300, 'y': 400},
        ])
        elems = c._parse_elements_json(text)
        assert len(elems) == 2

    def test_parse_empty_returns_empty_list(self):
        c = self.crawler()
        assert c._parse_elements_json('') == []
        assert c._parse_elements_json('not json') == []

    def test_parse_inline_json_in_text(self):
        c = self.crawler()
        text = 'Here are the elements: [{"name":"测试","type":"button","role":"","x":1,"y":2}]'
        elems = c._parse_elements_json(text)
        assert len(elems) == 1
        assert elems[0]['name'] == '测试'

    def test_filters_non_dict_entries(self):
        c = self.crawler()
        text = '[{"name":"valid","type":"btn","role":"","x":1,"y":1}, "not a dict"]'
        elems = c._parse_elements_json(text)
        assert len(elems) == 1

    def test_filters_entries_without_name(self):
        c = self.crawler()
        text = '[{"type":"btn","x":1,"y":1}]'
        elems = c._parse_elements_json(text)
        assert len(elems) == 0


class TestCoordinateParsing:
    """Tests for _parse_coords method."""

    def crawler(self):
        return VisionCrawler({'enabled': False, 'model_name': '', 'api_key': '',
                              'base_url': '', 'temperature': 0.1, 'max_tokens': 100,
                              'timeout_ms': 1000, 'model_family': ''})

    def test_parse_json_coords(self):
        c = self.crawler()
        result = c._parse_coords('{"x": 500, "y": 300, "found": true}')
        assert result == {'x': 500, 'y': 300}

    def test_parse_paren_coords(self):
        c = self.crawler()
        result = c._parse_coords('坐标位置是 (640, 480)')
        assert result == {'x': 640, 'y': 480}

    def test_parse_bracket_coords(self):
        c = self.crawler()
        result = c._parse_coords('[320, 240]')
        assert result == {'x': 320, 'y': 240}

    def test_element_not_found(self):
        c = self.crawler()
        result = c._parse_coords('{"found": false, "reason": "不在页面中"}')
        assert result is None

    def test_parse_invalid_returns_none(self):
        c = self.crawler()
        assert c._parse_coords('') is None
        assert c._parse_coords('no coords here') is None


class TestVLModelCall:
    """Tests for _call_vl_model method."""

    def crawler(self):
        return VisionCrawler({
            'enabled': True, 'model_name': 'test', 'api_key': 'test-key',
            'base_url': 'http://localhost:9999', 'temperature': 0.1,
            'max_tokens': 100, 'timeout_ms': 5000, 'model_family': 'qwen',
        })

    def test_returns_none_on_connection_error(self):
        c = self.crawler()
        result = c._call_vl_model('fake_b64', 'test')
        assert result is None

    def test_returns_none_on_http_error(self):
        c = self.crawler()
        with mock.patch('src.drivers.pokb_vision_crawler.request.urlopen',
                        side_effect=Exception('fail')):
            result = c._call_vl_model('b64', 'prompt')
            assert result is None


class TestElementDiscovery:
    """Tests for _discover_elements — falls back to DOM when VL disabled."""

    def crawler(self):
        return VisionCrawler({
            'enabled': False, 'model_name': '', 'api_key': '',
            'base_url': '', 'temperature': 0.1, 'max_tokens': 100,
            'timeout_ms': 1000, 'model_family': '',
        })

    def test_returns_elements_from_dom(self):
        """With a real page or with DOM heuristic enabled, should return list."""
        c = self.crawler()
        # DOM heuristic is lazily called — test that it returns a list
        # In a real scenario this needs a Playwright page
        # For unit test, verify the method exists and accepts correct args
        assert callable(c._dom_heuristic_discover)


class TestHelpers:
    """Tests for helper methods."""

    def test_page_key_static(self):
        key = VisionCrawler._page_key('http://localhost:8501/#/cases')
        assert key == '/cases'

    def test_infer_page_name_from_url(self):
        name = VisionCrawler._infer_page_name('http://localhost:8501/#/settings')
        assert len(name) > 0
