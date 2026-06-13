"""Exploration report data model."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExplorationReport:
    """Exploration report from AI Test Agent."""
    id: int = 0
    module_name: str = ""
    url: str = ""
    page_graph: str = ""       # JSON: page transition graph
    test_points: str = ""      # JSON: test points list
    suggested_cases: str = ""  # JSON: suggested test cases
    pokb_updates: str = ""     # JSON: POKB update suggestions
    created_at: str = ""
