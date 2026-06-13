"""Tests for SemanticAssertion — VL model semantic judgment."""
import pytest
from src.assertions.semantic_assertion import SemanticAssertion


@pytest.fixture
def assertion():
    return SemanticAssertion()


class TestSemanticAssertion:
    """Test semantic assertion logic."""

    def test_build_prompt(self, assertion):
        """Build VL prompt from expected text."""
        prompt = assertion.build_prompt("显示设备列表，至少有一条数据")
        assert "显示设备列表" in prompt
        assert "true" in prompt.lower() or "false" in prompt.lower()

    def test_parse_response_true(self, assertion):
        """Parse VL response as true."""
        result = assertion.parse_response("true")
        assert result.passed is True
        assert result.confidence > 0

    def test_parse_response_false(self, assertion):
        """Parse VL response as false."""
        result = assertion.parse_response("false")
        assert result.passed is False

    def test_parse_response_with_reasoning(self, assertion):
        """Parse VL response with reasoning."""
        result = assertion.parse_response(
            "true. 页面显示了设备列表，包含3条数据记录。"
        )
        assert result.passed is True
        assert "设备列表" in result.reasoning
