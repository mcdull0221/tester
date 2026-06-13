"""Scope Controller — intelligent exploration depth control."""
from __future__ import annotations
from loguru import logger


class ScopeController:
    """Control exploration scope based on page complexity."""

    def __init__(self, max_depth: int = 3, min_depth: int = 1):
        self.max_depth = max_depth
        self.min_depth = min_depth
        self.visited_count = 0
        self.total_budget = 50

    def should_continue(self, page_data: dict) -> bool:
        """Determine if exploration should continue."""
        if self.visited_count >= self.total_budget:
            logger.info("[Scope] Budget exhausted")
            return False
        return True

    def calculate_depth(self, page_data: dict) -> int:
        """Calculate exploration depth based on page complexity."""
        complexity = page_data.get("complexity_score", 0.5)
        if complexity < 0.3:
            return min(self.min_depth + 1, self.max_depth)
        elif complexity < 0.6:
            return min(self.min_depth + 2, self.max_depth)
        else:
            return self.max_depth

    def record_visit(self):
        """Record a page visit."""
        self.visited_count += 1

    def get_stats(self) -> dict:
        """Get scope statistics."""
        return {
            "visited": self.visited_count,
            "budget": self.total_budget,
            "remaining": self.total_budget - self.visited_count,
        }
