"""Tests for explorer orchestrator."""
import pytest
from unittest.mock import MagicMock
from src.explorers.explorer_orchestrator import ExplorerOrchestrator


class TestExplorerOrchestrator:
    def test_create_orchestrator(self):
        orch = ExplorerOrchestrator(headless=True)
        assert orch is not None

    def test_explore_returns_report(self):
        orch = ExplorerOrchestrator(headless=True)
        orch._vision_explorer = MagicMock()
        orch._executor = MagicMock()
        orch._designer = MagicMock()
        orch._knowledge_store = MagicMock()
        orch._mapper = MagicMock()
        orch._mapper.get_next_url.return_value = None

        report = orch.run_breadth_phase(start_url="https://example.com/list", max_pages=1)
        assert "pages_discovered" in report
        assert "test_cases_designed" in report
