"""Page Registry — load and query platform page-to-URL mappings.

Loads page_routes.yaml and provides lookup by platform + page name.
Supports exact match and fuzzy search.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import yaml


class PageRegistry:
    """Load and query the page-to-URL mapping registry.

    Usage::

        registry = PageRegistry()
        url = registry.resolve("示例平台", "新增网点")
        # → "/#/operation/position/spotManage"

        full = registry.resolve_full_url("示例平台", "新增网点")
        # → "https://app.example.com/#/operation/position/spotManage"
    """

    def __init__(self, registry_path: str = "config/page_routes.yaml"):
        self._registry_path = Path(registry_path)
        self._data: dict[str, dict] = {}
        self._loaded = False

    def _load(self) -> None:
        """Load the registry file if not already loaded."""
        if self._loaded:
            return
        try:
            if self._registry_path.exists():
                with open(self._registry_path, "r", encoding="utf-8") as f:
                    self._data = yaml.safe_load(f) or {}
        except Exception:
            self._data = {}
        self._loaded = True

    def reload(self) -> None:
        """Force reload the registry from disk."""
        self._loaded = False
        self._load()

    # ── Query ──────────────────────────────────────────

    def resolve(self, platform: str, page_name: str) -> Optional[str]:
        """Resolve a page name to its URL fragment.

        Returns the URL fragment (e.g. "/#/workbench/home") or None.
        """
        self._load()
        platform_data = self._data.get(platform, {})
        pages = platform_data.get("pages", {})
        return pages.get(page_name)

    def resolve_full_url(self, platform: str, page_name: str,
                         base_url: str = "") -> Optional[str]:
        """Resolve to a full URL (base_url + fragment).

        Uses the platform's base_url from the registry if base_url is not provided.
        """
        self._load()
        fragment = self.resolve(platform, page_name)
        if not fragment:
            return None

        if not base_url:
            platform_data = self._data.get(platform, {})
            base_url = platform_data.get("base_url", "")

        if not base_url:
            return fragment  # Return fragment as-is if no base

        return base_url.rstrip("/") + fragment

    def search(self, query: str, platform: str = "") -> list[tuple[str, str, str]]:
        """Fuzzy search page names across platforms.

        Returns list of (platform, page_name, url_fragment) tuples.
        """
        self._load()
        results: list[tuple[str, str, str]] = []

        platforms_to_search = [platform] if platform else list(self._data.keys())

        for plat in platforms_to_search:
            platform_data = self._data.get(plat, {})
            pages = platform_data.get("pages", {})
            for page_name, url_fragment in pages.items():
                if query in page_name:
                    results.append((plat, page_name, url_fragment))

        return results

    def list_pages(self, platform: str = "") -> dict[str, list[str]]:
        """List all page names grouped by platform."""
        self._load()
        if platform:
            platform_data = self._data.get(platform, {})
            pages = platform_data.get("pages", {})
            return {platform: list(pages.keys())}
        else:
            return {
                plat: list(data.get("pages", {}).keys())
                for plat, data in self._data.items()
            }

    @property
    def platforms(self) -> list[str]:
        self._load()
        return list(self._data.keys())
