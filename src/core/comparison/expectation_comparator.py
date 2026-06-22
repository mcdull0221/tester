"""Expectation vs actual comparator — determines if difference is a bug."""
from __future__ import annotations
import re


class ExpectationComparator:
    """Compare expected vs actual UI state, ignoring dynamic content."""

    IGNORE_PATTERNS = [
        r'\d{4}-\d{2}-\d{2}',
        r'\d{11}',
        r'订单号[：:]\s*\w+',
        r'当前时间',
    ]

    THRESHOLDS = {
        "text_match_ratio": 0.8,
        "color_diff": 30,
        "position_diff_px": 20,
    }

    def compare(self, expected: dict, actual: dict) -> dict:
        """Compare expected vs actual.

        Returns:
            {
                "is_match": bool,
                "gaps": [{"type": str, "description": str}],
                "ignored_fields": list[str]
            }
        """
        gaps = []
        ignored = []

        if "text" in expected and "text" in actual:
            exp_text = expected["text"]
            act_text = actual["text"]

            if self._should_ignore(exp_text) or self._should_ignore(act_text):
                ignored.append("text")
            elif exp_text != act_text:
                ratio = self._text_similarity(exp_text, act_text)
                if ratio < self.THRESHOLDS["text_match_ratio"]:
                    gaps.append({
                        "type": "wrong_text",
                        "description": f"期望文本 '{exp_text}'，实际文本 '{act_text}'",
                    })

        if "role" in expected and "role" in actual:
            if expected["role"] != actual["role"]:
                gaps.append({
                    "type": "wrong_role",
                    "description": f"期望角色 '{expected['role']}'，实际角色 '{actual['role']}'",
                })

        if "bbox" in expected and "bbox" in actual:
            exp_bbox = expected["bbox"]
            act_bbox = actual["bbox"]
            width_diff = abs((exp_bbox[2] - exp_bbox[0]) - (act_bbox[2] - act_bbox[0]))
            if width_diff > self.THRESHOLDS["position_diff_px"]:
                gaps.append({
                    "type": "layout_issue",
                    "description": f"宽度差异 {width_diff}px 超过阈值",
                })

        return {
            "is_match": len(gaps) == 0,
            "gaps": gaps,
            "ignored_fields": ignored,
        }

    def _should_ignore(self, text: str) -> bool:
        """Check if text matches any ignore pattern."""
        for pattern in self.IGNORE_PATTERNS:
            if re.search(pattern, text):
                return True
        return False

    def _text_similarity(self, a: str, b: str) -> float:
        """Simple character-level similarity ratio."""
        if not a or not b:
            return 0.0
        lcs_len = self._lcs_length(a, b)
        return lcs_len / max(len(a), len(b))

    def _lcs_length(self, a: str, b: str) -> int:
        """Compute longest common subsequence length."""
        m, n = len(a), len(b)
        dp = [[0] * (n + 1) for _ in range(m + 1)]
        for i in range(1, m + 1):
            for j in range(1, n + 1):
                if a[i - 1] == b[j - 1]:
                    dp[i][j] = dp[i - 1][j - 1] + 1
                else:
                    dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])
        return dp[m][n]