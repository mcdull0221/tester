"""Tests for TestAgent — main orchestrator."""
import pytest
import tempfile
import os
from unittest.mock import MagicMock, patch
from src.storage.case_model import TestCase, TestStep


@pytest.fixture
def temp_db():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        yield db_path


@pytest.fixture
def agent(temp_db):
    """Create TestAgent with mock dependencies."""
    from src.agents.test_agent import TestAgent
    from src.storage.exploration_store import ExplorationStore
    from src.storage.assertion_store import AssertionStore
    from src.storage.learning_store import LearningStore

    exploration_store = ExplorationStore(db_path=temp_db)
    assertion_store = AssertionStore(db_path=temp_db)
    learning_store = LearningStore(db_path=temp_db)

    _agent = TestAgent(
        case_store=MagicMock(),
        pokb=MagicMock(),
        rag_engine=MagicMock(),
        execution_store=MagicMock(),
        exploration_store=exploration_store,
        assertion_store=assertion_store,
        learning_store=learning_store,
    )

    yield _agent

    exploration_store._conn.close()
    assertion_store._conn.close()
    learning_store._conn.close()


class TestTestAgent:
    """Test TestAgent initialization and mode routing."""

    def test_initialization(self, agent):
        """Agent initializes with all dependencies."""
        assert agent is not None
        assert agent._case_store is not None
        assert agent._pokb is not None

    def test_mode_routing_explore(self, agent):
        """Route to explore mode."""
        with patch.object(agent, '_explore_handler') as mock_handler:
            mock_handler.return_value = MagicMock()
            agent.execute_mode("explore", url="http://a.com", module_name="测试")
            mock_handler.assert_called_once()

    def test_mode_routing_execute(self, agent):
        """Route to execute mode."""
        with patch.object(agent, '_execute_handler') as mock_handler:
            mock_handler.return_value = MagicMock()
            agent.execute_mode("execute", case=MagicMock())
            mock_handler.assert_called_once()

    def test_mode_routing_assert(self, agent):
        """Route to assert mode."""
        with patch.object(agent, '_assert_handler') as mock_handler:
            mock_handler.return_value = MagicMock()
            agent.execute_mode("assert", page=MagicMock(), expected="显示成功")
            mock_handler.assert_called_once()

    def test_mode_routing_learn(self, agent):
        """Route to learn mode."""
        with patch.object(agent, '_learn_handler') as mock_handler:
            mock_handler.return_value = MagicMock()
            agent.execute_mode("learn", execution_result=MagicMock())
            mock_handler.assert_called_once()

    def test_invalid_mode_raises(self, agent):
        """Invalid mode raises ValueError."""
        with pytest.raises(ValueError, match="Unknown mode"):
            agent.execute_mode("invalid_mode")
