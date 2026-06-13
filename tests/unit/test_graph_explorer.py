"""Tests for GraphExplorer."""
import pytest
from src.explorers.graph_explorer import GraphExplorer
from src.explorers.models import PageNode


class TestGraphExplorer:
    def test_initialization(self):
        explorer = GraphExplorer()
        assert explorer is not None
        assert explorer.graph is not None

    def test_bfs_traversal_order(self):
        explorer = GraphExplorer()
        explorer.graph.add_node(PageNode(url="http://a.com", title="A"))
        explorer.graph.add_node(PageNode(url="http://b.com", title="B"))
        explorer.graph.add_node(PageNode(url="http://c.com", title="C"))
        explorer.graph.add_edge("http://a.com", "http://b.com", "click")
        explorer.graph.add_edge("http://a.com", "http://c.com", "click")
        order = explorer.get_bfs_order("http://a.com")
        assert order[0] == "http://a.com"
        assert "http://b.com" in order[1:]
        assert "http://c.com" in order[1:]

    def test_should_explore_page(self):
        explorer = GraphExplorer()
        explorer.graph.add_node(PageNode(url="http://a.com", depth=0))
        assert explorer.should_explore("http://b.com", max_depth=3) is True
        explorer.graph.add_node(PageNode(url="http://c.com", depth=3))
        assert explorer.should_explore("http://d.com", max_depth=3) is False

    def test_add_page_and_stats(self):
        explorer = GraphExplorer()
        explorer.add_page("http://a.com", "页面A", depth=0)
        stats = explorer.get_stats()
        assert stats["pages_discovered"] == 1
