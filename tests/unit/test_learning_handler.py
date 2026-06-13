"""Tests for LearningHandler — dual-channel learning."""
import pytest
import tempfile
import os
import json
from unittest.mock import MagicMock
from src.storage.case_model import ExecutionResult, StepResult


@pytest.fixture
def handler():
    from src.agents.learning_handler import LearningHandler
    from src.storage.learning_store import LearningStore

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        store = LearningStore(db_path=db_path)
        pokb = MagicMock()
        rag_engine = MagicMock()

        yield LearningHandler(
            pokb=pokb,
            rag_engine=rag_engine,
            learning_store=store,
        )

        store.close()


class TestLearningHandler:
    """Test learning mode logic."""

    def test_initialization(self, handler):
        """Handler initializes with dependencies."""
        assert handler is not None
        assert handler._learning_store is not None

    def test_analyze_success(self, handler):
        """Analyze successful execution."""
        result = ExecutionResult(
            case_id="TC-001",
            result="通过",
            step_results=[
                StepResult(step=1, result="通过"),
                StepResult(step=2, result="通过"),
            ],
        )
        analysis = handler.analyze_execution(result)
        assert analysis["success_rate"] == 1.0
        assert analysis["total_steps"] == 2

    def test_analyze_failure(self, handler):
        """Analyze failed execution."""
        result = ExecutionResult(
            case_id="TC-001",
            result="失败",
            step_results=[
                StepResult(step=1, result="通过"),
                StepResult(step=2, result="失败", error="选择器超时"),
            ],
        )
        analysis = handler.analyze_execution(result)
        assert analysis["success_rate"] == 0.5
        assert len(analysis["failed_steps"]) == 1

    def test_suggest_pokb_update(self, handler):
        """Suggest POKB update for failed step."""
        suggestion = handler.suggest_pokb_update(
            page_url="http://example.com/device",
            element_name="提交按钮",
            old_selector="button.old",
            error="选择器超时"
        )
        assert suggestion["action"] == "update"
        assert suggestion["element_name"] == "提交按钮"

    def test_save_learning_record(self, handler):
        """Save a learning record."""
        record_id = handler.save_record(
            exec_id="EXEC-001",
            update_type="pokb",
            update_detail='{"action": "add", "element": "提交按钮"}'
        )
        assert record_id is not None
        assert record_id > 0
