"""Context Manager — Agent working memory for tracking exploration state."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PageState:
    """Current page state snapshot."""
    url: str = ""
    title: str = ""
    elements: list[str] = field(default_factory=list)
    screenshot_path: str = ""
    dom_snapshot: str = ""


class ContextManager:
    """Maintain Agent's working memory during exploration/execution.

    Tracks:
    - current_page: The page the Agent is currently on
    - page_graph: Discovered page transitions (source -> [{target, action}])
    - element_cache: Temporary element -> selector cache (session scope)
    - execution_history: Steps executed in this session
    """

    def __init__(self):
        self.current_page: Optional[PageState] = None
        self.page_graph: dict[str, list[dict]] = {}
        self.element_cache: dict[str, str] = {}
        self.execution_history: list[dict] = []

    def set_current_page(self, page: PageState):
        """Update current page state."""
        self.current_page = page

    def add_page_transition(self, source: str, target: str, action: str):
        """Record a page transition from source to target."""
        if source not in self.page_graph:
            self.page_graph[source] = []
        existing = [t for t in self.page_graph[source] if t["target"] == target]
        if not existing:
            self.page_graph[source].append({"target": target, "action": action})

    def cache_element(self, name: str, selector: str):
        """Cache an element name -> selector mapping."""
        self.element_cache[name] = selector

    def get_cached_selector(self, name: str) -> Optional[str]:
        """Get cached selector for an element."""
        return self.element_cache.get(name)

    def add_execution_record(self, step_no: int, action: str,
                             result: str, selector: str = "",
                             error: str = ""):
        """Add an execution record to history."""
        self.execution_history.append({
            "step_no": step_no,
            "action": action,
            "result": result,
            "selector": selector,
            "error": error,
        })

    def get_summary(self) -> dict:
        """Get a summary of current context state."""
        pages_visited = set()
        if self.current_page:
            pages_visited.add(self.current_page.url)
        for sources in self.page_graph.values():
            for t in sources:
                pages_visited.add(t["target"])

        return {
            "pages_visited": len(pages_visited),
            "transitions": sum(len(v) for v in self.page_graph.values()),
            "cached_elements": len(self.element_cache),
            "execution_steps": len(self.execution_history),
        }

    def clear(self):
        """Clear all context (start fresh exploration)."""
        self.current_page = None
        self.page_graph = {}
        self.element_cache = {}
        self.execution_history = []
