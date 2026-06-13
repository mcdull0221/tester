"""Tests for PageAnalyzer."""
import pytest
from src.explorers.page_analyzer import PageAnalyzer


class TestPageAnalyzer:
    def test_initialization(self):
        analyzer = PageAnalyzer()
        assert analyzer is not None

    def test_analyze_page_structure(self):
        analyzer = PageAnalyzer()
        page_data = {
            "url": "https://example.com/device",
            "title": "设备管理",
            "elements": ["搜索框", "表格", "新增按钮", "分页"],
            "dom_snapshot": "<div>...</div>",
        }
        result = analyzer.analyze_structure(page_data)
        assert result is not None
        assert "page_type" in result
        assert result["element_count"] == 4

    def test_calculate_complexity(self):
        analyzer = PageAnalyzer()
        simple = {"elements": ["按钮"], "interactions": []}
        assert analyzer.calculate_complexity(simple) < 0.3
        complex_page = {
            "elements": ["搜索框", "表格", "新增按钮", "编辑按钮", "删除按钮", "分页", "筛选器"],
            "interactions": [{"type": "click"}, {"type": "fill"}, {"type": "select"}],
        }
        assert analyzer.calculate_complexity(complex_page) > 0.5

    def test_infer_page_type(self):
        analyzer = PageAnalyzer()
        assert analyzer._infer_page_type(["表格"], "设备列表") == "list"
        assert analyzer._infer_page_type(["新增按钮"], "新增设备") == "form"
        assert analyzer._infer_page_type(["详情"], "设备详情") == "detail"
