"""Assertion Knowledge Base — stores learned assertion patterns."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
from loguru import logger


@dataclass
class AssertionPattern:
    """A learned assertion pattern."""
    feature: str           # e.g., "登录成功"
    visual_cues: list[str] = field(default_factory=list)  # e.g., ["用户头像", "欢迎语"]
    assertion_text: str = ""  # e.g., "显示用户头像和欢迎语"
    confidence: float = 0.8
    source: str = "learned"  # "learned" | "manual" | "default"


class AssertionKnowledgeBase:
    """In-memory knowledge base for assertion patterns."""

    def __init__(self):
        self._patterns: dict[str, AssertionPattern] = {}
        self._load_defaults()

    def _load_defaults(self):
        """Load default assertion patterns."""
        defaults = [
            AssertionPattern(
                feature="登录成功",
                visual_cues=["用户头像", "欢迎语", "首页"],
                assertion_text="显示用户头像和欢迎语",
                confidence=0.9,
                source="default",
            ),
            AssertionPattern(
                feature="操作成功",
                visual_cues=["成功提示", "绿色提示"],
                assertion_text="显示成功提示",
                confidence=0.9,
                source="default",
            ),
            AssertionPattern(
                feature="列表有数据",
                visual_cues=["数据行", "列表项"],
                assertion_text="列表中显示至少一条数据",
                confidence=0.85,
                source="default",
            ),
        ]
        for p in defaults:
            self._patterns[p.feature] = p

    def get_pattern(self, feature: str) -> Optional[AssertionPattern]:
        """Get assertion pattern by feature name."""
        return self._patterns.get(feature)

    def add_pattern(self, pattern: AssertionPattern):
        """Add or update an assertion pattern."""
        self._patterns[pattern.feature] = pattern

    def list_patterns(self) -> list[AssertionPattern]:
        """List all assertion patterns."""
        return list(self._patterns.values())

    def search(self, query: str) -> list[AssertionPattern]:
        """Search patterns by query string."""
        results = []
        query_lower = query.lower()
        for pattern in self._patterns.values():
            if (query_lower in pattern.feature.lower() or
                query_lower in pattern.assertion_text.lower()):
                results.append(pattern)
        return results
