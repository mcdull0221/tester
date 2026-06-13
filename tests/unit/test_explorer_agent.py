"""Tests for ExplorerAgent."""
import pytest
from unittest.mock import MagicMock, patch
from src.explorers.explorer_agent import ExplorerAgent


class TestExplorerAgent:
    def test_initialization(self):
        agent = ExplorerAgent()
        assert agent is not None
        assert agent.graph_explorer is not None
        assert agent.page_analyzer is not None

    def test_explore_url(self):
        agent = ExplorerAgent()
        with patch.object(agent, '_take_screenshot', return_value="base64data"):
            with patch.object(agent.page_analyzer, 'analyze_structure') as mock_analyze:
                mock_analyze.return_value = {"page_type": "list", "complexity_score": 0.5}
                result = agent.explore_url("https://example.com", max_depth=1)
                assert result is not None
                assert "pages_visited" in result
                assert result["pages_visited"] == 1

    def test_should_stop(self):
        agent = ExplorerAgent()
        assert agent.should_stop() is False
        agent.scope_controller.visited_count = 100
        assert agent.should_stop() is True