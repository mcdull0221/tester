"""Tests for requirement parser - parses different input sources."""
import pytest
from src.explorers.requirement_parser import parse_requirement


class TestParseRequirement:
    def test_parse_text_file(self, tmp_path):
        f = tmp_path / "req.md"
        f.write_text("# 登录功能\n用户可以使用账号密码登录系统\n", encoding="utf-8")
        result = parse_requirement(str(f))
        assert result["source"] == "file"
        assert "登录" in result["content"]
        assert result["format"] == "md"

    def test_parse_html_file(self, tmp_path):
        f = tmp_path / "req.html"
        f.write_text("<h1>测试需求</h1><p>功能A</p>", encoding="utf-8")
        result = parse_requirement(str(f))
        assert result["format"] == "html"
        assert "功能A" in result["content"]

    def test_parse_text_content(self):
        result = parse_requirement(None, text_content="这是一个需求文档")
        assert result["source"] == "text"
        assert "需求文档" in result["content"]

    def test_extract_functional_points(self):
        result = parse_requirement(None, text_content="1. 用户登录\n2. 商品搜索\n3. 订单管理\n")
        points = result.get("functional_points", [])
        assert len(points) >= 2
