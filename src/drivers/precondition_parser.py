"""Precondition Parser — parse precondition text into executable actions.

Converts free-text preconditions like:
  "1. 已登录系统
   2. 已进入新增网点页面
   3. 代理列表不为空"

Into structured PreconditionAction objects that the execution engine can act upon.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class PreconditionAction:
    """A single executable precondition action.

    Attributes:
        type: Action type — "login", "navigate", "data_check", "unknown"
        params: Type-specific parameters dict
        raw_text: Original text line (preserved for debugging)
    """
    type: str          # "login" | "navigate" | "data_check" | "unknown"
    params: dict = field(default_factory=dict)
    raw_text: str = ""


class PreconditionParser:
    """Parse precondition text into structured, executable actions.

    Pattern matching rules (in priority order):
      1. "已登录" / "登录" / "已登入" → login
      2. "已进入X页面" / "已在X页面" / "位于X页面" → navigate
      3. "X不为空" / "X已存在" / "X已配置" → data_check
      4. Other lines → unknown (preserved as raw text)
    """

    # ── Patterns ───────────────────────────────────────

    _LOGIN_PATTERNS = [
        re.compile(r'已登[录入].*系统'),
        re.compile(r'^登[录入].*$'),
        re.compile(r'已登[录入]'),
    ]

    _NAVIGATE_PATTERNS = [
        # "已进入X页面" / "已进入X界面"
        re.compile(r'已进入(.+?)(?:页面|界面)'),
        # "已在X页面"
        re.compile(r'已在(.+?)(?:页面|界面)'),
        # "位于X页面"
        re.compile(r'位于(.+?)(?:页面|界面)'),
    ]

    _DATA_CHECK_PATTERNS = [
        # "X不为空"
        re.compile(r'(.+?)不为空'),
        # "X已存在"
        re.compile(r'(.+?)已存在'),
        # "X已配置"
        re.compile(r'(.+?)已(配置|设置|准备)'),
        # "X列表不为空"
        re.compile(r'(.+?)列表不为空'),
    ]

    def __init__(self, page_registry=None):
        """Initialize with an optional PageRegistry for URL resolution.

        Args:
            page_registry: PageRegistry instance for resolving page names to URLs.
        """
        self._registry = page_registry

    # ── Main parse method ──────────────────────────────

    def parse(self, preconditions_text: str) -> list[PreconditionAction]:
        """Parse multi-line precondition text into a list of actions.

        Each non-empty line is analyzed independently. Lines starting with
        numbers like "1." or "1、" are stripped of the prefix.
        """
        if not preconditions_text or not preconditions_text.strip():
            return []

        actions: list[PreconditionAction] = []
        lines = preconditions_text.strip().split('\n')

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Strip numeric prefix: "1. ", "1、", "(1) "
            cleaned = re.sub(r'^[（(]?\d+[)）]?[.、\s]+', '', line).strip()
            if not cleaned:
                continue

            action = self._parse_line(cleaned)
            actions.append(action)

        return actions

    def _parse_line(self, line: str) -> PreconditionAction:
        """Parse a single cleaned line into a PreconditionAction."""
        # 1. Login check
        for pattern in self._LOGIN_PATTERNS:
            if pattern.search(line):
                return PreconditionAction(
                    type="login",
                    params={},
                    raw_text=line,
                )

        # 2. Navigate check
        for pattern in self._NAVIGATE_PATTERNS:
            m = pattern.search(line)
            if m:
                page_name = m.group(1).strip()
                return PreconditionAction(
                    type="navigate",
                    params={"target": page_name},
                    raw_text=line,
                )

        # 3. Data check
        for pattern in self._DATA_CHECK_PATTERNS:
            m = pattern.search(line)
            if m:
                entity = m.group(1).strip()
                condition = "not_empty" if "空" in line else "exists" if "存在" in line else "configured"
                return PreconditionAction(
                    type="data_check",
                    params={"entity": entity, "condition": condition},
                    raw_text=line,
                )

        # 4. Unknown
        return PreconditionAction(
            type="unknown",
            params={},
            raw_text=line,
        )

    # ── URL inference ──────────────────────────────────

    def infer_target_url(self, preconditions_text: str,
                         platform: str = "示例平台") -> str | None:
        """Try to infer target URL from precondition text.

        Searches for navigate actions (e.g. "已进入新增网点页面") and
        resolves via PageRegistry. Falls back to KB semantic search if
        the registry has no match.

        Returns the last resolved URL as the final destination page,
        or None if nothing can be inferred.
        """
        actions = self.parse(preconditions_text)
        last_url: str | None = None

        for action in actions:
            if action.type == "navigate" and self._registry:
                page_name = action.params.get("target", "")
                if page_name:
                    # Try exact match first
                    fragment = self._registry.resolve(platform, page_name)
                    if fragment:
                        last_url = self._registry.resolve_full_url(platform, page_name)
                    else:
                        # Try fuzzy search in registry
                        matches = self._registry.search(page_name, platform)
                        if matches:
                            _, matched_name, fragment = matches[0]
                            last_url = self._registry.resolve_full_url(platform, matched_name)
                        else:
                            # Fallback to KB semantic search
                            last_url = self._kb_search_url(page_name)

        return last_url

    # ── KB semantic search fallback ─────────────────────

    def _kb_search_url(self, page_name: str) -> str | None:
        """Try to find a URL via knowledge base semantic search.

        Searches the ChromaDB knowledge base for documents mentioning
        the page name and attempts to extract a URL pattern.
        """
        try:
            from src.knowledge.rag_engine import RAGEngine
            kb = RAGEngine()
            results = kb.search(
                query=f"{page_name} 页面 URL 地址",
                max_results=3,
            )
            for result in results:
                content = result.get("content", "") or ""
                # Try to extract a URL-like pattern
                import re
                urls = re.findall(
                    r'(?:https?://[^\s]+|/#/[^\s"\')\]>,]+)',
                    content
                )
                if urls:
                    return urls[0]
            return None
        except Exception:
            return None

    # ── Utility ────────────────────────────────────────

    def has_login(self, preconditions_text: str) -> bool:
        """Check if preconditions include a login requirement."""
        actions = self.parse(preconditions_text)
        return any(a.type == "login" for a in actions)

    def get_page_names(self, preconditions_text: str) -> list[str]:
        """Extract page names from navigate-type preconditions."""
        actions = self.parse(preconditions_text)
        return [a.params.get("target", "")
                for a in actions if a.type == "navigate"]
