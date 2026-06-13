"""Interaction Detector — discover operations and dependencies."""
from __future__ import annotations
from typing import Optional
from loguru import logger


class InteractionDetector:
    """Detect interactions and their dependencies on a page."""

    def detect_interactions(self, elements: list[dict]) -> list[dict]:
        """Detect possible interactions from page elements."""
        interactions = []
        for elem in elements:
            name = elem.get("name", "")
            elem_type = elem.get("type", "")
            action_type = self._infer_action_type(name, elem_type)
            if action_type:
                interactions.append({
                    "name": name,
                    "action_type": action_type,
                    "source_element": name,
                    "target": "",
                })
        return interactions

    def detect_dependencies(self, interactions: list[dict]) -> list[dict]:
        """Detect dependencies between interactions."""
        dependencies = []
        fills = [i for i in interactions if i["action_type"] == "fill"]
        clicks = [i for i in interactions if i["action_type"] == "click"]
        for fill in fills:
            for click in clicks:
                if self._are_related(fill, click):
                    dependencies.append({
                        "source": fill["name"],
                        "target": click["name"],
                        "dependency_type": "prerequisite",
                        "description": f"必须先填写{fill['name']}才能{click['name']}",
                    })
        return dependencies

    def _infer_action_type(self, name: str, elem_type: str) -> Optional[str]:
        """Infer action type from element name and type."""
        if elem_type == "input" or "输入" in name or "搜索" in name:
            return "fill"
        elif elem_type == "button" or "按钮" in name:
            return "click"
        elif elem_type == "select" or "下拉" in name:
            return "select"
        elif elem_type == "link" or "链接" in name:
            return "navigate"
        elif elem_type == "table" or "表格" in name:
            return "view"
        return None

    def _are_related(self, interaction1: dict, interaction2: dict) -> bool:
        """Check if two interactions are related."""
        name1 = interaction1.get("name", "")
        name2 = interaction2.get("name", "")
        words1 = set(name1)
        words2 = set(name2)
        common = words1 & words2
        return len(common) > 0
