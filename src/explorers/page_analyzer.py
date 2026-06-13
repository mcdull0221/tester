"""Page Analyzer — AI understands page content and structure."""
from __future__ import annotations
import json
import os
from typing import Optional
from loguru import logger


class PageAnalyzer:
    """Analyze page content using VL model and heuristics."""

    def analyze_structure(self, page_data: dict) -> dict:
        """Analyze page structure from DOM and elements."""
        elements = page_data.get("elements", [])
        title = page_data.get("title", "")
        page_type = self._infer_page_type(elements, title)
        complexity = self.calculate_complexity({"elements": elements, "interactions": []})
        return {
            "url": page_data.get("url", ""),
            "title": title,
            "page_type": page_type,
            "complexity_score": complexity,
            "element_count": len(elements),
        }

    def calculate_complexity(self, page_data: dict) -> float:
        """Calculate page complexity score (0-1)."""
        elements = page_data.get("elements", [])
        interactions = page_data.get("interactions", [])
        elem_count = len(elements)
        elem_score = min(elem_count / 20, 0.5)
        int_count = len(interactions)
        int_score = min(int_count / 10, 0.3)
        type_score = 0.1
        if any("form" in str(e).lower() for e in elements):
            type_score = 0.2
        elif any("table" in str(e).lower() for e in elements):
            type_score = 0.15
        return min(elem_score + int_score + type_score, 1.0)

    def _infer_page_type(self, elements: list, title: str) -> str:
        """Infer page type from elements and title."""
        title_lower = title.lower()
        elem_str = " ".join(str(e) for e in elements).lower()
        if "列表" in title_lower or "table" in elem_str:
            return "list"
        elif "表单" in title_lower or "form" in elem_str or "新增" in elem_str:
            return "form"
        elif "详情" in title_lower or "detail" in elem_str:
            return "detail"
        elif "仪表" in title_lower or "dashboard" in elem_str:
            return "dashboard"
        return "unknown"
