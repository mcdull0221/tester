"""Graph Explorer — BFS/DFS page traversal."""
from __future__ import annotations
from collections import deque
from typing import Optional
from loguru import logger

from src.explorers.models import ExplorationGraph, PageNode


class GraphExplorer:
    """Explore pages using BFS/DFS traversal."""

    def __init__(self):
        self.graph = ExplorationGraph(root_url="")

    def get_bfs_order(self, start_url: str) -> list[str]:
        """Get BFS traversal order from start URL."""
        visited = set()
        queue = deque([start_url])
        order = []
        while queue:
            url = queue.popleft()
            if url in visited:
                continue
            visited.add(url)
            order.append(url)
            for edge in self.graph.edges:
                if edge.source_url == url and edge.target_url not in visited:
                    queue.append(edge.target_url)
        return order

    def should_explore(self, url: str, max_depth: int = 3) -> bool:
        """Determine if a page should be explored."""
        if url in self.graph.nodes:
            return False
        max_node_depth = max((n.depth for n in self.graph.nodes.values()), default=0)
        if max_node_depth >= max_depth:
            return False
        return True

    def add_page(self, url: str, title: str, depth: int = 0):
        """Add a discovered page to the graph."""
        node = PageNode(url=url, title=title, depth=depth)
        self.graph.add_node(node)
        logger.info(f"[GraphExplorer] Added page: {title} ({url})")

    def add_transition(self, source_url: str, target_url: str, action: str):
        """Add a page transition."""
        self.graph.add_edge(source_url, target_url, action)

    def get_next_url(self) -> Optional[str]:
        """Get the next URL to explore (BFS order)."""
        if not self.graph.nodes:
            return self.graph.root_url
        visited = set(self.graph.nodes.keys())
        for edge in self.graph.edges:
            if edge.target_url not in visited:
                return edge.target_url
        return None

    def get_stats(self) -> dict:
        """Get exploration statistics."""
        return {
            "pages_discovered": len(self.graph.nodes),
            "transitions_found": len(self.graph.edges),
            "max_depth": max((n.depth for n in self.graph.nodes.values()), default=0),
        }
