"""Tests for explorer data models."""
import pytest
from src.explorers.models import (
    PageNode, PageEdge, ExplorationGraph,
    PageAnalysis, Interaction, InteractionDependency,
    ExplorationTask, ExplorationResult,
    VisionPageSnapshot, ExplorationPath, DesignedTestCase,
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


class TestVisionPageSnapshot:
    def test_create_snapshot(self):
        snap = VisionPageSnapshot(
            url="https://example.com/list",
            screenshot_b64="base64data",
            page_type="list",
            page_title="列表页",
            elements=[{"type": "button", "text": "创建"}],
            navigation_links=[{"text": "菜单项", "type": "sidebar"}],
            anomalies=["控制台错误"],
            suggested_actions=[{"action": "click", "target": "创建"}],
            depth_score=0.8,
        )
        assert snap.page_type == "list"
        assert len(snap.elements) == 1
        assert snap.depth_score == 0.8


class TestExplorationPath:
    def test_create_path(self):
        path = ExplorationPath(
            steps=[
                {"url": "https://example.com/list", "action": "navigate"},
                {"url": "https://example.com/list", "action": "click", "target": "创建"},
                {"url": "https://example.com/create", "action": "navigate"},
            ],
            pages_visited=["https://example.com/list", "https://example.com/create"],
        )
        assert len(path.steps) == 3
        assert len(path.pages_visited) == 2


class TestDesignedTestCase:
    def test_create_case(self):
        case = DesignedTestCase(
            id="TC-探索-20260615-001",
            name="停用确认",
            priority="P0",
            source="exploration",
            steps=[{"action": "click", "target": "停用", "expected": "弹出确认"}],
            exploration_path=["列表页", "点击停用"],
        )
        assert case.priority == "P0"
        assert case.source == "exploration"
