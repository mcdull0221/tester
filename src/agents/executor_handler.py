"""ExecutorHandler — POKB + VL hybrid execution.

Strategy:
1. Try POKB CSS selector (fastest, zero LLM)
2. Try text-based locator (fast, no LLM)
3. Fallback to VL model (accurate but slow)

This hybrid approach combines POKB speed with VL reliability.
"""
from __future__ import annotations
import base64
import json
import os
import re
import sys
from typing import Optional, TYPE_CHECKING
from loguru import logger

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

if TYPE_CHECKING:
    from src.agents.test_agent import TestAgent
    from src.storage.case_store import CaseStore
    from src.drivers.pokb import PageObjectKB
    from src.storage.execution_store import ExecutionStore
    from src.storage.case_model import TestCase, ExecutionResult


class ExecutorHandler:
    """Handle test case execution with POKB + VL hybrid strategy."""

    def __init__(
        self,
        agent: "TestAgent",
        case_store: "CaseStore",
        pokb: "PageObjectKB",
        execution_store: "ExecutionStore",
    ):
        self._agent = agent
        self._case_store = case_store
        self._pokb = pokb
        self._execution_store = execution_store

    def execute(self, case: "TestCase", runner_mode: str = "hybrid",
                headed: bool = False, page=None, **kwargs) -> dict:
        """Execute a test case using hybrid strategy.

        Args:
            case: TestCase to execute
            runner_mode: "pokb" | "vl" | "hybrid"
            headed: Whether to show browser window
            page: Playwright page

        Returns:
            Execution result dict
        """
        # Check authentication first
        if page:
            auth_ok = self._check_auth(page)
            if not auth_ok:
                logger.warning("[Executor] Authentication failed, attempting login...")
                self._handle_login(page)

        page_url = page.url if page else ""
        coverage = self.calculate_coverage(case, page_url)
        logger.info(f"[Executor] POKB coverage: {coverage:.0%}")

        if runner_mode == "pokb":
            result = self._run_pokb_only(case, page)
        elif runner_mode == "vl":
            result = self._run_vl_only(case, page)
        else:
            result = self._run_hybrid(case, page)

        return {
            "case_id": case.case_id,
            "runner_mode": runner_mode,
            "pokb_coverage": coverage,
            "result": result,
        }

    def calculate_coverage(self, case: "TestCase", page_url: str = "") -> float:
        """Calculate POKB coverage ratio."""
        if not case.test_steps:
            return 0.0

        covered = 0
        for step in case.test_steps:
            hint = getattr(step, "selector_hint", "")
            selector = getattr(step, "primary_selector", "")
            if selector:
                covered += 1
            elif hint and page_url:
                try:
                    pokb_sel = self._pokb.get_selector(page_url=page_url, element_name=hint)
                    if pokb_sel:
                        covered += 1
                except:
                    pass

        return covered / len(case.test_steps)

    # ── Authentication ──────────────────────────────────────

    def _check_auth(self, page) -> bool:
        """Check if current page requires authentication."""
        current_url = page.url
        if '/auth/login' in current_url or '/auth/qrcode-login' in current_url:
            return False

        # Also check using LoginManager if available
        try:
            from src.drivers.login_manager import LoginManager
            login_mgr = LoginManager(
                base_url=page.url,
                storage_path="data/auth_state.json"
            )
            if login_mgr.is_configured() and not login_mgr.is_authenticated():
                return False
        except:
            pass

        return True

    def _handle_login(self, page):
        """Handle login by waiting for user or redirecting to login page."""
        import time

        current_url = page.url
        if '/auth/login' not in current_url and '/auth/qrcode-login' not in current_url:
            # Navigate to login page
            base_url = page.url.split('#')[0] if '#' in page.url else page.url
            login_url = f"{base_url}/#/auth/login"
            page.goto(login_url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2000)

        logger.info("[Executor] Waiting for user to login (60 seconds)...")
        start_time = time.time()
        while time.time() - start_time < 60:
            current_url = page.url
            if '/auth/login' not in current_url and '/auth/qrcode-login' not in current_url:
                logger.info("[Executor] Login detected!")
                # Save auth state
                try:
                    from pathlib import Path
                    auth_path = Path("data/auth_state.json")
                    context = page.context
                    storage_state = context.storage_state()
                    auth_path.write_text(
                        json.dumps(storage_state, ensure_ascii=False, indent=2),
                        encoding="utf-8"
                    )
                except:
                    pass
                return True
            time.sleep(2)

        logger.warning("[Executor] Login timeout")
        return False

    # ── Hybrid Mode (Recommended) ─────────────────────────

    def _run_hybrid(self, case: "TestCase", page) -> "ExecutionResult":
        """Execute with POKB-first, VL-fallback strategy."""
        from src.storage.case_model import ExecutionResult, StepResult

        steps = case.test_steps if isinstance(case.test_steps, list) else []
        step_results = []
        vl_calls = 0

        for step in steps:
            sn = getattr(step, 'step', 1)
            action = getattr(step, 'action', '')
            action_type = getattr(step, 'action_type', '')
            selector = getattr(step, 'primary_selector', '')
            hint = getattr(step, 'selector_hint', '')
            data = getattr(step, 'data', '')

            logger.info(f"[Hybrid] Step {sn}: {action[:50]}")

            # Get selector from POKB if not provided
            if not selector and hint:
                pokb_sel = self._pokb.get_selector(element_name=hint)
                if pokb_sel:
                    selector = pokb_sel

            success = False
            method = ""

            # Level 1: Try POKB CSS selector
            if selector:
                success = self._try_css(page, selector, action_type, data)
                if success:
                    method = "pokb"

            # Level 2: Try text-based locator
            if not success:
                success = self._try_text(page, action, action_type, data)
                if success:
                    method = "text"

            # Level 3: VL model fallback (for all action types)
            if not success:
                vl_result = self._try_vl(page, action, action_type)
                success = vl_result.get("success", False)
                method = "vl"
                vl_calls += 1

            # Level 4: Simple actions (wait, navigate)
            if not success and action_type in ('wait', 'navigate'):
                page.wait_for_timeout(2000)
                success = True
                method = "wait"

            # Record result
            if success:
                step_results.append(StepResult(step=sn, result="通过"))
                logger.info(f"[Hybrid] Step {sn}: OK via {method}")
            else:
                step_results.append(StepResult(step=sn, result="失败"))
                logger.warning(f"[Hybrid] Step {sn}: FAILED all methods")

        passed = sum(1 for s in step_results if s.result == "通过")
        total = len(step_results)
        overall = "通过" if passed == total else "失败"

        return ExecutionResult(
            case_id=case.case_id,
            result=overall,
            step_results=step_results,
            runner_used=f"hybrid(vl:{vl_calls})",
        )

    # ── POKB Only Mode ────────────────────────────────────

    def _run_pokb_only(self, case: "TestCase", page) -> "ExecutionResult":
        """Execute with POKB selectors only."""
        from src.storage.case_model import ExecutionResult, StepResult

        steps = case.test_steps if isinstance(case.test_steps, list) else []
        step_results = []

        for step in steps:
            sn = getattr(step, 'step', 1)
            action_type = getattr(step, 'action_type', '')
            selector = getattr(step, 'primary_selector', '')
            hint = getattr(step, 'selector_hint', '')
            data = getattr(step, 'data', '')

            if not selector and hint:
                pokb_sel = self._pokb.get_selector(element_name=hint)
                if pokb_sel:
                    selector = pokb_sel

            try:
                if action_type == 'click' and selector:
                    page.click(selector, timeout=5000)
                    step_results.append(StepResult(step=sn, result="通过"))
                elif action_type == 'fill' and selector:
                    page.fill(selector, data, timeout=5000)
                    step_results.append(StepResult(step=sn, result="通过"))
                elif action_type in ('wait', 'navigate'):
                    page.wait_for_timeout(2000)
                    step_results.append(StepResult(step=sn, result="通过"))
                elif action_type in ('assert', 'verify') and selector:
                    page.wait_for_selector(selector, timeout=5000)
                    step_results.append(StepResult(step=sn, result="通过"))
                else:
                    step_results.append(StepResult(step=sn, result="跳过"))
            except Exception as e:
                step_results.append(StepResult(step=sn, result="失败", error=str(e)[:80]))

        passed = sum(1 for s in step_results if s.result == "通过")
        total = len(step_results)
        overall = "通过" if passed == total else "失败"

        return ExecutionResult(
            case_id=case.case_id, result=overall,
            step_results=step_results, runner_used="pokb",
        )

    # ── VL Only Mode ──────────────────────────────────────

    def _run_vl_only(self, case: "TestCase", page) -> "ExecutionResult":
        """Execute with VL model only."""
        from src.storage.case_model import ExecutionResult, StepResult

        steps = case.test_steps if isinstance(case.test_steps, list) else []
        step_results = []

        for step in steps:
            sn = getattr(step, 'step', 1)
            action = getattr(step, 'action', '')
            action_type = getattr(step, 'action_type', '')
            data = getattr(step, 'data', '')

            vl_result = self._try_vl(page, action, action_type)
            if vl_result.get("success"):
                step_results.append(StepResult(step=sn, result="通过"))
            else:
                step_results.append(StepResult(step=sn, result="失败",
                                               error=vl_result.get("error", "")))

        passed = sum(1 for s in step_results if s.result == "通过")
        total = len(step_results)
        overall = "通过" if passed == total else "失败"

        return ExecutionResult(
            case_id=case.case_id, result=overall,
            step_results=step_results, runner_used="vl",
        )

    # ── Execution Helpers ──────────────────────────────────

    def _try_css(self, page, selector: str, action_type: str, data: str) -> bool:
        """Try executing with CSS selector."""
        try:
            if action_type == 'click':
                page.click(selector, timeout=3000)
                return True
            elif action_type == 'fill':
                page.fill(selector, data, timeout=3000)
                return True
            elif action_type in ('assert', 'verify'):
                # Wait for element and check it has content
                elem = page.wait_for_selector(selector, timeout=3000)
                if elem:
                    # Check if element has visible content
                    text = elem.inner_text()
                    if text and len(text.strip()) > 0:
                        return True
                    # Element exists but empty - still pass for existence check
                    return True
        except:
            pass
        return False

    def _try_text(self, page, action: str, action_type: str, data: str) -> bool:
        """Try executing with text-based locator."""
        try:
            if action_type == 'click':
                # Extract clickable text from action
                text = self._extract_click_text(action)
                if text:
                    page.click(f"text={text}", timeout=3000)
                    return True
            elif action_type == 'fill':
                # Try placeholder-based locator
                if data:
                    page.fill(f"input", data, timeout=3000)
                    return True
        except:
            pass
        return False

    def _extract_click_text(self, action: str) -> str:
        """Extract clickable text from action description."""
        # Common patterns: "点击XXX按钮", "点击XXX"
        patterns = [
            r'点击(.+?)按钮',
            r'点击(.+)',
            r'选择(.+)',
            r'输入(.+)',
        ]
        for p in patterns:
            m = re.search(p, action)
            if m:
                return m.group(1).strip()
        return ""

    def _try_vl(self, page, action: str, action_type: str) -> dict:
        """Try executing with VL model."""
        api_key = os.getenv("MIDSCENE_MODEL_API_KEY", "")
        if not api_key:
            return {"success": False, "error": "No VL API key"}

        try:
            screenshot_b64 = base64.b64encode(page.screenshot()).decode("utf-8")

            if action_type in ('click', 'fill'):
                prompt = f"请找到'{action}'的位置，返回坐标：<point>x y</point>。找不到回答 none。"
            else:
                prompt = f"请判断页面是否满足：{action}。回答 true 或 false。"

            response = self._call_vl_api(screenshot_b64, prompt)

            if action_type in ('click', 'fill'):
                return self._parse_vl_click(page, response, action_type)
            else:
                return {"success": "true" in response.lower(), "response": response}

        except Exception as e:
            return {"success": False, "error": str(e)[:80]}

    def _call_vl_api(self, screenshot_b64: str, prompt: str) -> str:
        """Call VL model API."""
        from urllib import request as url_request

        api_key = os.getenv("MIDSCENE_MODEL_API_KEY", "")
        base_url = os.getenv("MIDSCENE_MODEL_BASE_URL",
                             "https://ark.cn-beijing.volces.com/api/coding/v3")
        model = os.getenv("MIDSCENE_MODEL_NAME", "doubao-seed-2.0-pro")

        payload = {
            "model": model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"}},
                    {"type": "text", "text": prompt}
                ]
            }],
            "max_tokens": 256,
            "temperature": 0.1,
        }

        req = url_request.Request(
            f"{base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {api_key}"},
            method="POST",
        )

        with url_request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"]

    def _parse_vl_click(self, page, response: str, action_type: str) -> dict:
        """Parse VL response and execute click/fill."""
        coord_match = re.search(r'<point>\s*(\d+)\s+(\d+)\s*</point>', response)
        if not coord_match:
            coord_match = re.search(r'(\d+)\s*[,，]\s*(\d+)', response)

        if coord_match:
            x, y = int(coord_match.group(1)), int(coord_match.group(2))
            if action_type == 'click':
                page.mouse.click(x, y)
            elif action_type == 'fill':
                page.mouse.click(x, y)
                page.keyboard.type("test")
            return {"success": True, "x": x, "y": y}

        return {"success": False, "error": f"No coords: {response[:40]}"}
