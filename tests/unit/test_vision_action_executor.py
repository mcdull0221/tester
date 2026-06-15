"""Tests for VL action executor - translates VL intent to Playwright actions."""
import pytest
from unittest.mock import MagicMock
from src.explorers.vision_action_executor import VisionActionExecutor


class TestVisionActionExecutor:
    def test_parse_click_action(self):
        page = MagicMock()
        loc = MagicMock()
        loc.count.return_value = 1
        page.get_by_text.return_value = loc
        executor = VisionActionExecutor(page=page)
        action = {"action": "click", "target": "创建活动物料", "reason": "测试创建"}
        result = executor.execute_action(action)
        assert result["success"] is True
        assert result["action"] == "click"

    def test_parse_fill_action(self):
        page = MagicMock()
        loc = MagicMock()
        loc.is_visible.return_value = True
        page.locator.return_value.first = loc
        executor = VisionActionExecutor(page=page)
        action = {"action": "fill", "target": "模板名称", "value": "测试", "reason": "测试搜索"}
        result = executor.execute_action(action)
        assert result["success"] is True
        assert result["action"] == "fill"

    def test_unknown_action_returns_error(self):
        executor = VisionActionExecutor(page=MagicMock())
        action = {"action": "fly_to_moon", "target": "moon"}
        result = executor.execute_action(action)
        assert result["success"] is False
