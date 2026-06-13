"""Tests for AssertionStore — assertion results and baselines."""
import pytest
import tempfile
import os

@pytest.fixture
def temp_db():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        yield db_path

@pytest.fixture
def store(temp_db):
    from src.storage.assertion_store import AssertionStore
    s = AssertionStore(db_path=temp_db)
    yield s
    s.close()


class TestAssertionStore:
    """Test assertion result and baseline storage."""

    def test_insert_assertion_result(self, store):
        """Insert an assertion result."""
        result_id = store.insert_result(
            exec_id="EXEC-001",
            case_id="TC-001",
            step_no=1,
            assertion_text="显示设备列表",
            passed=True,
            level="semantic",
            confidence=0.95,
            screenshot_path="/tmp/screenshot.png"
        )
        assert result_id is not None

    def test_insert_baseline(self, store):
        """Insert an assertion baseline."""
        baseline_id = store.insert_baseline(
            case_id="TC-001",
            step_no=1,
            assertion_text="显示设备列表",
            baseline_image="/tmp/baseline.png",
            assertion_level="regression"
        )
        assert baseline_id is not None

    def test_get_baseline(self, store):
        """Get baseline by case_id and step_no."""
        store.insert_baseline(
            case_id="TC-001", step_no=1,
            assertion_text="显示设备列表",
            baseline_image="/tmp/baseline.png",
            assertion_level="regression"
        )
        baseline = store.get_baseline("TC-001", step_no=1)
        assert baseline is not None
        assert baseline["assertion_text"] == "显示设备列表"
