"""Site mapper — track explored pages (skeleton for Phase 1a)."""
from __future__ import annotations


class SiteMapper:
    """Track explored pages and navigation (placeholder)."""

    def __init__(self):
        self._pages: list[dict] = []

    def record_page(self, url: str, title: str):
        """Record explored page."""
        self._pages.append({"url": url, "title": title})

    def get_pages(self) -> list[dict]:
        """Get all explored pages."""
        return self._pages.copy()
