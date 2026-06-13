"""Tests for explorer data models."""
import pytest
from src.explorers.models import (
    PageNode, PageEdge, ExplorationGraph,
    PageAnalysis, Interaction, InteractionDependency,
    ExplorationTask, ExplorationResult,
)


class TestPageNode:
    def test_create_page_node(self):
        node = PageNode(url="https://example.com/device", title="设备管理", depth=1)
        assert node.url == "https://example.com/device"
        assert node.title == "设备管理"
        assert node.depth == 1
        assert node.elements == []
        assert node.scenarios == []

    def test_page_node_with_elements(self):
        node = PageNode(url="http://test.com", title="测试页", elements=[{"name": "按钮", "type": "button"}])
        assert len(node.elements) == 1


class TestExplorationGraph:
    def test_create_graph(self):
        graph = ExplorationGraph(root_url="https://example.com")
        assert graph.root_url == "https://example.com"
        assert graph.nodes == {}
        assert graph.edges == []

    def test_add_node(self):
        graph = ExplorationGraph(root_url="https://example.com")
        node = PageNode(url="https://example.com/a", title="页面A")
        graph.add_node(node)
        assert "https://example.com/a" in graph.nodes

    def test_add_edge(self):
        graph = ExplorationGraph(root_url="https://example.com")
        graph.add_node(PageNode(url="http://a.com", title="A"))
        graph.add_node(PageNode(url="http://b.com", title="B"))
        graph.add_edge("http://a.com", "http://b.com", "点击链接")
        assert len(graph.edges) == 1


class TestExplorationTask:
    def test_create_task(self):
        task = ExplorationTask(url="https://example.com", module_name="测试模块", max_depth=3)
        assert task.url == "https://example.com"
        assert task.status == "pending"


class TestExplorationResult:
    def test_create_result(self):
        result = ExplorationResult(task_url="https://example.com", pages_visited=5, test_cases_generated=10)
        assert result.pages_visited == 5
        assert result.test_cases_generated == 10
