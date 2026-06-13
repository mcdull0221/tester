"""BasicAssertion — DOM-based visual checks (zero LLM).

Parses natural language expected results into programmable checks:
- "显示登录按钮" → visibility check
- "文本为'欢迎'" → text content check
- "页面跳转到首页" → URL check
- "输入框为空" → empty value check
- "列表有数据" → list not empty check
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
from typing import Optional
from loguru import logger


@dataclass
class CheckResult:
    """Result of a single basic check."""
    check_type: str
    target: str
    passed: bool
    expected: str = ""
    actual: str = ""


class BasicAssertion:
    """Parse expected text into programmable DOM checks."""

    # Pattern definitions for parsing expected text
    PATTERNS = {
        "visibility": [
            re.compile(r"显示(.+)"),
            re.compile(r"(.+)可见"),
        ],
        "text": [
            re.compile(r"文本[为是]?[「『\"'](.+?)[」』\"']"),
            re.compile(r"显示[「『\"'](.+?)[」』\"']"),
        ],
        "url": [
            re.compile(r"页面?跳转到(.+)"),
            re.compile(r"导航到(.+)"),
        ],
        "empty": [
            re.compile(r"(.+?)为空"),
            re.compile(r"(.+?)是空的"),
        ],
        "list_not_empty": [
            re.compile(r"列表有数据"),
            re.compile(r"显示至少一条"),
        ],
    }

    def parse_expected(self, expected: str) -> list[dict]:
        """Parse expected text into check definitions.

        Args:
            expected: Natural language expected result

        Returns:
            List of check dicts with type, target, and params
        """
        checks = []

        # Try each pattern type
        for check_type, patterns in self.PATTERNS.items():
            for pattern in patterns:
                match = pattern.search(expected)
                if match:
                    check = self._build_check(check_type, match, expected)
                    if check:
                        checks.append(check)
                    break  # One match per type

        return checks

    def _build_check(self, check_type: str, match: re.Match,
                     original: str) -> Optional[dict]:
        """Build a check dict from a regex match."""
        if check_type == "visibility":
            target = match.group(1).strip()
            if not target:
                return None
            return {"type": "visibility", "target": target}

        elif check_type == "text":
            text = match.group(1).strip()
            return {"type": "text", "target": "page", "expected_text": text}

        elif check_type == "url":
            url = match.group(1).strip()
            return {"type": "url", "target": "page", "expected_url": url}

        elif check_type == "empty":
            target = match.group(1).strip()
            return {"type": "empty", "target": target}

        elif check_type == "list_not_empty":
            return {"type": "list_not_empty", "target": "list"}

        return None
