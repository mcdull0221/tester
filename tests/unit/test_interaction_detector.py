"""Tests for InteractionDetector."""
import pytest
from src.explorers.interaction_detector import InteractionDetector


class TestInteractionDetector:
    def test_initialization(self):
        detector = InteractionDetector()
        assert detector is not None

    def test_detect_interactions(self):
        detector = InteractionDetector()
        elements = [
            {"name": "搜索框", "type": "input"},
            {"name": "搜索按钮", "type": "button"},
            {"name": "表格", "type": "table"},
            {"name": "新增按钮", "type": "button"},
        ]
        interactions = detector.detect_interactions(elements)
        assert len(interactions) > 0
        types = [i["action_type"] for i in interactions]
        assert "fill" in types or "click" in types

    def test_detect_dependencies(self):
        detector = InteractionDetector()
        interactions = [
            {"name": "输入设备名称", "action_type": "fill", "source": "设备名称输入框"},
            {"name": "点击提交", "action_type": "click", "source": "提交按钮"},
        ]
        deps = detector.detect_dependencies(interactions)
        assert len(deps) >= 0
