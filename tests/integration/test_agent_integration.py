"""Integration tests for AI Test Agent."""
import pytest
import tempfile
import os
from unittest.mock import MagicMock


@pytest.fixture
def full_setup():
    """Create a full agent setup with real stores."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        pokb_path = os.path.join(tmpdir, "pokb.db")

        from src.storage.case_store import CaseStore
        from src.storage.execution_store import ExecutionStore
        from src.storage.exploration_store import ExplorationStore
        from src.storage.assertion_store import AssertionStore
        from src.storage.learning_store import LearningStore
        from src.drivers.pokb import PageObjectKB
        from src.agents.test_agent import TestAgent

        case_store = CaseStore(db_path=db_path)
        execution_store = ExecutionStore(db_path=db_path)
        exploration_store = ExplorationStore(db_path=db_path)
        assertion_store = AssertionStore(db_path=db_path)
        learning_store = LearningStore(db_path=db_path)
        pokb = PageObjectKB(db_path=pokb_path)

        agent = TestAgent(
            case_store=case_store,
            pokb=pokb,
            rag_engine=MagicMock(),
            execution_store=execution_store,
            exploration_store=exploration_store,
            assertion_store=assertion_store,
            learning_store=learning_store,
        )

        yield {
            "agent": agent,
            "case_store": case_store,
            "pokb": pokb,
            "exploration_store": exploration_store,
            "assertion_store": assertion_store,
            "learning_store": learning_store,
        }

        # Cleanup: close all connections
        case_store.close()
        execution_store.close()
        exploration_store.close()
        assertion_store.close()
        learning_store.close()
        pokb.close()


class TestAgentIntegration:
    """End-to-end integration tests."""

    def test_explore_mode_full_flow(self, full_setup):
        """Test explore mode through the full flow."""
        agent = full_setup["agent"]

        result = agent.execute_mode(
            "explore",
            url="https://example.com/device",
            module_name="设备中心",
            max_depth=1,
        )

        assert result is not None
        assert result["report_id"] is not None
        assert result["module_name"] == "设备中心"

    def test_assert_mode_basic(self, full_setup):
        """Test basic assertion mode."""
        agent = full_setup["agent"]

        result = agent.execute_mode(
            "assert",
            expected="显示登录按钮",
            assertion_level="basic",
        )

        assert result is not None
        assert result["level"] == "basic"

    def test_full_cycle_explore_assert_learn(self, full_setup):
        """Test complete cycle: explore → assert → learn."""
        agent = full_setup["agent"]

        # Step 1: Explore
        explore_result = agent.execute_mode(
            "explore",
            url="https://example.com/device",
            module_name="设备中心",
        )
        assert explore_result["report_id"] is not None

        # Step 2: Assert
        assert_result = agent.execute_mode(
            "assert",
            expected="显示设备列表",
            assertion_level="basic",
        )
        assert assert_result["passed"] is True

        # Step 3: Learn (from a mock execution result)
        from src.storage.case_model import ExecutionResult, StepResult
        exec_result = ExecutionResult(
            case_id="TC-001",
            result="通过",
            step_results=[StepResult(step=1, result="通过")],
        )
        learn_result = agent.execute_mode(
            "learn",
            execution_result=exec_result,
        )
        assert learn_result["record_id"] is not None
