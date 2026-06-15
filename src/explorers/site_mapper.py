"""Breadth-first site mapper - discovers all reachable pages."""
from __future__ import annotations
from collections import deque
from loguru import logger


class SiteMapper:
    """Discover all pages in a site using breadth-first traversal."""

    def __init__(self, vision_explorer, action_executor, knowledge_store):
        self._explorer = vision_explorer
        self._executor = action_executor
        self._store = knowledge_store
        self._queue: deque = deque()
        self._visited: set[str] = set()

    def enqueue_url(self, url: str):
        if url not in self._visited and url not in self._queue:
            self._queue.append(url)

    def queue_size(self) -> int:
        return len(self._queue)

    def mark_visited(self, url: str):
        self._visited.add(url)
        if url in self._queue:
            self._queue.remove(url)

    def is_visited(self, url: str) -> bool:
        return url in self._visited

    def get_next_url(self) -> str | None:
        while self._queue:
            url = self._queue.popleft()
            if url not in self._visited:
                return url
        return None
