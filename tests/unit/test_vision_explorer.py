"""Tests for VL-driven explorer engine."""
import pytest
from unittest.mock import MagicMock
from src.explorers.vision_explorer import VisionExplorer


class TestVisionExplorer:
    def test_create_explorer(self):
        explorer = VisionExplorer(vl_api_key="test_key", headless=True)
        assert explorer is not None

    def test_calculate_depth_score_low(self):
        explorer = VisionExplorer(vl_api_key="test", headless=True)
        score = explorer.calculate_depth_score(element_count=3, has_form=False, has_modal=False)
        assert score < 0.5

    def test_calculate_depth_score_high(self):
        explorer = VisionExplorer(vl_api_key="test", headless=True)
        score = explorer.calculate_depth_score(element_count=25, has_form=True, has_modal=True)
        assert score > 0.7

    def test_should_continue_exploring(self):
        explorer = VisionExplorer(vl_api_key="test", headless=True)
        assert explorer.should_continue(depth=1, max_depth=3, pages_visited=5, max_pages=50) is True
        assert explorer.should_continue(depth=3, max_depth=3, pages_visited=5, max_pages=50) is False

    def test_build_vl_prompt(self):
        explorer = VisionExplorer(vl_api_key="test", headless=True)
        prompt = explorer.build_analysis_prompt(url="https://example.com/list", completed_actions=[])
        assert "https://example.com/list" in prompt
        assert "JSON" in prompt
