"""Tests for ScopeController."""
import pytest
from src.explorers.scope_controller import ScopeController


class TestScopeController:
    def test_initialization(self):
        controller = ScopeController()
        assert controller is not None
        assert controller.max_depth == 3

    def test_should_continue_simple_page(self):
        controller = ScopeController()
        page_data = {"complexity_score": 0.2, "elements": ["按钮"]}
        assert controller.should_continue(page_data) is True

    def test_should_stop_budget_exhausted(self):
        controller = ScopeController()
        controller.visited_count = 50
        assert controller.should_continue({}) is False

    def test_calculate_depth(self):
        controller = ScopeController()
        simple = {"complexity_score": 0.2}
        assert controller.calculate_depth(simple) <= 2
        complex_page = {"complexity_score": 0.8}
        assert controller.calculate_depth(complex_page) >= 2
