"""Tests for knowledge graph SQLite storage."""
import pytest
import tempfile
import os
from src.storage.knowledge_graph_store import KnowledgeGraphStore


@pytest.fixture
def store():
    db = tempfile.mktemp(suffix=".db")
    s = KnowledgeGraphStore(db_path=db)
    yield s
    s.close()
    os.unlink(db)


class TestPageNodes:
    def test_add_page_node(self, store):
        store.add_page_node(
            url="https://example.com/list",
            title="列表页",
            page_type="list",
            element_count=20,
            depth_score=0.8,
        )
        node = store.get_page_node("https://example.com/list")
        assert node is not None
        assert node["title"] == "列表页"
        assert node["page_type"] == "list"

    def test_update_page_node(self, store):
        store.add_page_node(url="https://example.com/a", title="A", page_type="list", element_count=5, depth_score=0.3)
        store.update_page_node("https://example.com/a", element_count=15, depth_score=0.7)
        node = store.get_page_node("https://example.com/a")
        assert node["element_count"] == 15
        assert node["depth_score"] == 0.7

    def test_list_all_pages(self, store):
        store.add_page_node(url="https://example.com/a", title="A", page_type="list", element_count=5, depth_score=0.3)
        store.add_page_node(url="https://example.com/b", title="B", page_type="form", element_count=10, depth_score=0.6)
        pages = store.list_all_pages()
        assert len(pages) == 2


class TestNavigationEdges:
    def test_add_navigation_edge(self, store):
        store.add_page_node(url="https://example.com/a", title="A", page_type="list", element_count=5, depth_score=0.3)
        store.add_page_node(url="https://example.com/b", title="B", page_type="form", element_count=10, depth_score=0.6)
        store.add_navigation_edge("https://example.com/a", "https://example.com/b", "button:创建")
        edges = store.get_navigation_edges("https://example.com/a")
        assert len(edges) == 1
        assert edges[0]["target_url"] == "https://example.com/b"


class TestTestCases:
    def test_add_test_case(self, store):
        case_id = store.add_test_case(
            name="停用确认",
            priority="P0",
            source="exploration",
            steps_json='[{"action":"click","target":"停用"}]',
            exploration_path='["列表页","点击停用"]',
        )
        assert case_id > 0

    def test_get_test_cases_for_page(self, store):
        store.add_page_node(url="https://example.com/a", title="A", page_type="list", element_count=5, depth_score=0.3)
        store.add_test_case(name="用例1", priority="P0", source="exploration", steps_json="[]", exploration_path="[]", page_url="https://example.com/a")
        cases = store.get_test_cases_for_page("https://example.com/a")
        assert len(cases) == 1


class TestBugs:
    def test_add_bug(self, store):
        bug_id = store.add_bug(
            title="控制台路由错误",
            severity="major",
            page_url="https://example.com/list",
            description="6个route component invalid错误",
        )
        assert bug_id > 0

    def test_get_bugs_for_page(self, store):
        store.add_bug(title="bug1", severity="minor", page_url="https://example.com/a", description="desc")
        bugs = store.get_bugs_for_page("https://example.com/a")
        assert len(bugs) == 1
