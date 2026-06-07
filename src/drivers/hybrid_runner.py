"""Hybrid runner — Auto mode: POKB first, Midscene fallback on failure.

Strategy:
  1. Execute with WebTestRunner (POKB, zero-LLM, fast)
  2. If passes → return result immediately (runner_used="pokb")
  3. If fails → retry with MidsceneRunner (visual AI)
  4. If Midscene passes → count as self-healing event
  5. Return the best result
"""

from __future__ import annotations

import time

from loguru import logger

from src.drivers.pokb import PageObjectKB
from src.storage.case_model import TestCase, ExecutionResult


class HybridRunner:
    """Auto mode: try POKB first, fall back to Midscene on failure.

    Same interface contract as WebTestRunner and MidsceneRunner.
    Each execute_case() call creates its own browser instances internally
    (one for POKB attempt, optionally one for Midscene retry).
    """

    def __init__(
        self,
        pokb: PageObjectKB,
        *,
        headless: bool = True,
        viewport_width: int = 1920,
        viewport_height: int = 1080,
        screenshot_dir: str = "data/screenshots",
        base_url: str = "http://localhost:8501/",
        browser_type: str = "chromium",
        login_manager=None,
        midscene_config: dict | None = None,
    ):
        self.pokb = pokb
        self._headless = headless
        self._viewport_width = viewport_width
        self._viewport_height = viewport_height
        self._screenshot_dir = screenshot_dir
        self._base_url = base_url
        self._browser_type = browser_type
        self._login_manager = login_manager
        self._midscene_config = midscene_config

    def execute_case(self, case: TestCase, session_manager=None) -> ExecutionResult:
        """Try POKB first; on failure, retry with Midscene visual AI.

        Args:
            case: The test case to execute.
            session_manager: Optional shared SessionManager for browser reuse.
        """
        t_start = time.time()

        # Resolve base_url: case.target_url > self._base_url (global default)
        resolved_url = getattr(case, 'target_url', '') or ''
        effective_base_url = resolved_url if resolved_url else self._base_url

        # ── Pass 1: WebTestRunner (POKB, zero-LLM) ──
        logger.info(f"▶ [Auto] 执行用例: [{case.case_id}] {case.test_item[:60]}")
        logger.debug(f"  → 尝试 POKB 模式")

        from src.drivers.web_driver import WebTestRunner
        pokb_runner = WebTestRunner(
            self.pokb,
            headless=self._headless,
            viewport_width=self._viewport_width,
            viewport_height=self._viewport_height,
            screenshot_dir=self._screenshot_dir,
            browser_type=self._browser_type,
            base_url=effective_base_url,
            login_manager=self._login_manager,
        )

        try:
            result1 = pokb_runner.execute_case(case, session_manager=session_manager)
        except Exception as e:
            logger.warning(f"  POKB 执行异常: {e}")
            result1 = ExecutionResult(
                case_id=case.case_id,
                result='错误',
                fail_reason=f"POKB异常: {e}",
                duration_ms=int((time.time() - t_start) * 1000),
                actual_result=f"POKB执行异常: {str(e)[:200]}",
            )

        if result1.result == '通过':
            result1.runner_used = 'pokb'
            logger.info(f"  ✓ POKB 通过 ({result1.duration_ms}ms)")
            return result1

        # ── Pass 2: MidsceneRunner (visual AI fallback) ──
        logger.info(f"  → POKB 失败({result1.fail_reason[:80]})，回退 Midscene 视觉模式")

        from src.drivers.midscene_runner import MidsceneRunner
        midscene_runner = MidsceneRunner(
            self.pokb,
            headless=self._headless,
            viewport_width=self._viewport_width,
            viewport_height=self._viewport_height,
            screenshot_dir=self._screenshot_dir,
            browser_type=self._browser_type,
            base_url=effective_base_url,
            login_manager=self._login_manager,
            midscene_config=self._midscene_config,
            use_midscene_js=(self._midscene_config or {}).get('enabled', False),
        )

        try:
            result2 = midscene_runner.execute_case(case, session_manager=session_manager)
        except Exception as e:
            logger.error(f"  Midscene 执行异常: {e}")
            result2 = ExecutionResult(
                case_id=case.case_id,
                result='错误',
                fail_reason=f"Midscene异常: {e}",
                duration_ms=int((time.time() - t_start) * 1000),
                actual_result=f"Midscene执行异常: {str(e)[:200]}",
            )

        result2.runner_used = 'midscene'

        # Count as self-healing if Midscene recovered a POKB failure
        if result2.result == '通过':
            result2.self_heal_events = result1.self_heal_events + 1
            logger.info(f"  ✓ Midscene 自愈成功 (自愈{result2.self_heal_events}次, {result2.duration_ms}ms)")
        else:
            result2.duration_ms = int((time.time() - t_start) * 1000)
            logger.info(f"  ✗ Midscene 也失败: {result2.fail_reason[:80]}")

        return result2
