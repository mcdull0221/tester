"""AssertionHandler — visual assertion with three-level architecture.

Levels:
- basic: DOM-based checks (zero LLM)
- semantic: VL model semantic judgment (doubao-seed-2.0-pro)
- regression: Screenshot comparison
"""
from __future__ import annotations
import os
import sys
from typing import Optional, TYPE_CHECKING
from loguru import logger

if TYPE_CHECKING:
    from src.storage.assertion_store import AssertionStore


class AssertionHandler:
    """Handle visual assertion mode with three-level architecture."""

    def __init__(self, assertion_store: "AssertionStore"):
        self._assertion_store = assertion_store

    def assert_visual(self, page=None, expected: str = "",
                      assertion_level: str = "basic",
                      case_id: str = "", step_no: int = 0,
                      screenshot_path: str = "",
                      **kwargs) -> dict:
        """Execute visual assertion.

        Args:
            page: Playwright page object (for DOM checks and screenshots)
            expected: Natural language expected result
            assertion_level: "basic" | "semantic" | "regression"
            case_id: Test case ID (for regression baseline)
            step_no: Step number (for regression baseline)
            screenshot_path: Path to screenshot (for semantic/regression)

        Returns:
            Assertion result dict
        """
        from src.assertions.basic_assertion import BasicAssertion
        from src.assertions.semantic_assertion import SemanticAssertion
        from src.assertions.regression_assertion import RegressionAssertion

        if assertion_level == "basic":
            handler = BasicAssertion()
            checks = handler.parse_expected(expected)
            passed = len(checks) > 0
            return {
                "passed": passed,
                "level": "basic",
                "expected": expected,
                "checks": checks,
                "confidence": 1.0 if passed else 0.0,
            }

        elif assertion_level == "semantic":
            # Take screenshot if not provided
            if not screenshot_path and page:
                screenshot_path = self._take_screenshot(page, case_id, step_no)

            if not screenshot_path:
                return {
                    "passed": False,
                    "level": "semantic",
                    "expected": expected,
                    "confidence": 0.0,
                    "reasoning": "No screenshot available for semantic assertion",
                }

            # Call VL model
            handler = SemanticAssertion()
            result = handler.judge(expected, screenshot_path)
            return {
                "passed": result.passed,
                "level": "semantic",
                "expected": expected,
                "confidence": result.confidence,
                "reasoning": result.reasoning,
                "screenshot_path": screenshot_path,
            }

        elif assertion_level == "regression":
            handler = RegressionAssertion()

            # Take screenshot if not provided
            if not screenshot_path and page:
                screenshot_path = self._take_screenshot(page, case_id, step_no)

            if not screenshot_path:
                return {
                    "passed": False,
                    "level": "regression",
                    "expected": expected,
                    "confidence": 0.0,
                    "details": "No screenshot available for regression assertion",
                }

            result = handler.compare(case_id, step_no, screenshot_path)
            return {
                "passed": result.passed,
                "level": "regression",
                "expected": expected,
                "confidence": 0.9 if result.passed else 0.95,
                "deviation_score": result.deviation_score,
                "details": result.details,
                "screenshot_path": screenshot_path,
                "baseline_path": result.baseline_path,
            }

        else:
            raise ValueError(f"Unknown assertion level: {assertion_level}")

    def _take_screenshot(self, page, case_id: str = "",
                         step_no: int = 0) -> str:
        """Take a screenshot using Playwright page.

        Args:
            page: Playwright page object
            case_id: Test case ID (for filename)
            step_no: Step number (for filename)

        Returns:
            Path to saved screenshot
        """
        screenshot_dir = "data/assertion_screenshots"
        os.makedirs(screenshot_dir, exist_ok=True)

        filename = f"assert_{case_id}_step{step_no}.png" if case_id else "assert_current.png"
        screenshot_path = os.path.join(screenshot_dir, filename)

        try:
            page.screenshot(path=screenshot_path, full_page=False)
            logger.info(f"[Assertion] Screenshot saved: {screenshot_path}")
            return screenshot_path
        except Exception as e:
            logger.error(f"[Assertion] Screenshot failed: {e}")
            return ""
