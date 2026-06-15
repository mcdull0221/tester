"""Data models for AI exploratory testing."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class PageNode:
    """A discovered page in the exploration graph."""
    url: str
    title: str = ""
    depth: int = 0
    elements: list[dict] = field(default_factory=list)
    scenarios: list[dict] = field(default_factory=list)
    screenshot_path: str = ""
    analyzed_at: Optional[datetime] = None


@dataclass
class PageEdge:
    """A transition between pages."""
    source_url: str
    target_url: str
    action: str
    element_name: str = ""


@dataclass
class ExplorationGraph:
    """Graph of discovered pages and their relationships."""
    root_url: str
    nodes: dict[str, PageNode] = field(default_factory=dict)
    edges: list[PageEdge] = field(default_factory=list)

    def add_node(self, node: PageNode):
        self.nodes[node.url] = node

    def add_edge(self, source_url: str, target_url: str, action: str):
        self.edges.append(PageEdge(source_url, target_url, action))

    def get_unvisited_neighbors(self, url: str) -> list[str]:
        visited = set(self.nodes.keys())
        neighbors = []
        for edge in self.edges:
            if edge.source_url == url and edge.target_url not in visited:
                neighbors.append(edge.target_url)
        return neighbors


@dataclass
class PageAnalysis:
    """AI analysis result for a page."""
    url: str
    title: str
    page_type: str
    elements: list[dict] = field(default_factory=list)
    interactions: list[dict] = field(default_factory=list)
    business_logic: str = ""
    complexity_score: float = 0.0


@dataclass
class Interaction:
    """A discovered interaction on a page."""
    name: str
    action_type: str
    source_element: str
    target: str = ""
    dependencies: list[str] = field(default_factory=list)


@dataclass
class InteractionDependency:
    """Dependency between interactions."""
    source: str
    target: str
    dependency_type: str
    description: str = ""


@dataclass
class ExplorationTask:
    """A task for exploring a URL."""
    url: str
    module_name: str = ""
    max_depth: int = 3
    status: str = "pending"
    created_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


@dataclass
class ExplorationResult:
    """Result of an exploration task."""
    task_url: str
    pages_visited: int = 0
    pages_analyzed: int = 0
    test_cases_generated: int = 0
    test_cases_executed: int = 0
    test_cases_passed: int = 0
    test_cases_failed: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class VisionPageSnapshot:
    """VL model's analysis of a page screenshot."""
    url: str
    screenshot_b64: str
    page_type: str  # list, form, detail, modal, dashboard
    page_title: str
    elements: list[dict] = field(default_factory=list)
    navigation_links: list[dict] = field(default_factory=list)
    anomalies: list[str] = field(default_factory=list)
    suggested_actions: list[dict] = field(default_factory=list)
    depth_score: float = 0.0


@dataclass
class ExplorationPath:
    """Record of exploration steps taken."""
    steps: list[dict] = field(default_factory=list)
    pages_visited: list[str] = field(default_factory=list)


@dataclass
class DesignedTestCase:
    """Test case designed during exploration."""
    id: str
    name: str
    priority: str  # P0, P1, P2
    source: str  # exploration, manual
    steps: list[dict] = field(default_factory=list)
    exploration_path: list[str] = field(default_factory=list)
    discovered_at: str = ""
