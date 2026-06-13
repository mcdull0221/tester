"""Tests for BasicAssertion — DOM-based visual checks."""
import pytest
from src.assertions.basic_assertion import BasicAssertion


@pytest.fixture
def assertion():
    return BasicAssertion()


class TestBasicAssertion:
    """Test basic assertion logic."""

    def test_parse_visibility_check(self, assertion):
        """Parse visibility check from natural language."""
        checks = assertion.parse_expected("显示登录按钮")
        assert len(checks) == 1
        assert checks[0]["type"] == "visibility"
        assert checks[0]["target"] == "登录按钮"

    def test_parse_text_check(self, assertion):
        """Parse text content check."""
        checks = assertion.parse_expected("文本为'欢迎'")
        assert len(checks) == 1
        assert checks[0]["type"] == "text"
        assert checks[0]["expected_text"] == "欢迎"

    def test_parse_url_check(self, assertion):
        """Parse URL redirect check."""
        checks = assertion.parse_expected("页面跳转到首页")
        assert len(checks) == 1
        assert checks[0]["type"] == "url"
        assert checks[0]["expected_url"] == "首页"

    def test_parse_empty_check(self, assertion):
        """Parse empty field check."""
        checks = assertion.parse_expected("输入框为空")
        assert len(checks) == 1
        assert checks[0]["type"] == "empty"

    def test_parse_list_check(self, assertion):
        """Parse list has data check."""
        checks = assertion.parse_expected("列表有数据")
        assert len(checks) == 1
        assert checks[0]["type"] == "list_not_empty"

    def test_parse_multiple_checks(self, assertion):
        """Parse multiple conditions."""
        checks = assertion.parse_expected("显示登录按钮，文本为'欢迎'")
        assert len(checks) == 2

    def test_parse_unrecognized(self, assertion):
        """Unrecognized text returns empty list."""
        checks = assertion.parse_expected("页面看起来正常")
        assert len(checks) == 0
