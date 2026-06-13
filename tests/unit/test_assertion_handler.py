"""Tests for AssertionHandler — visual assertion orchestrator."""
import pytest
import tempfile
import os
from src.agents.assertion_handler import AssertionHandler


@pytest.fixture
def handler():
    from src.storage.assertion_store import AssertionStore
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        store = AssertionStore(db_path=db_path)
        yield AssertionHandler(assertion_store=store)
        store._conn.close()


class TestAssertionHandler:
    """Test assertion handler routing."""

    def test_basic_assertion(self, handler):
        """Route to basic assertion."""
        result = handler.assert_visual(
            expected="显示登录按钮",
            assertion_level="basic"
        )
        assert result["level"] == "basic"
        assert "checks" in result

    def test_semantic_assertion(self, handler):
        """Route to semantic assertion."""
        result = handler.assert_visual(
            expected="显示设备列表",
            assertion_level="semantic"
        )
        assert result["level"] == "semantic"
        assert "confidence" in result

    def test_regression_assertion(self, handler):
        """Route to regression assertion."""
        result = handler.assert_visual(
            expected="页面布局正确",
            assertion_level="regression",
            case_id="TC-001",
            step_no=1
        )
        assert result["level"] == "regression"

    def test_invalid_level_raises(self, handler):
        """Invalid assertion level raises ValueError."""
        with pytest.raises(ValueError, match="Unknown assertion level"):
            handler.assert_visual(expected="test", assertion_level="invalid")
