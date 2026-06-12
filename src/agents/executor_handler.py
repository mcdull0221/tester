"""ExecutorHandler — test case execution with smart mode selection.

Workflow:
1. Calculate POKB coverage for the case
2. Select runner mode based on coverage
3. Execute with selected runner
4. Collect results and trigger learning

Modes:
- pokb: CSS selectors from POKB (zero LLM, fastest)
- vl: VL model understands page visually (most reliable)
- auto: POKB first, VL fallback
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


# Coverage thresholds for mode selection
POKB_HIGH_THRESHOLD = 0.8
POKB_LOW_THRESHOLD = 0.5


class ExecutorHandler:
    """Handle test case execution with smart mode selection."""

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

    def execute(self, case: "TestCase", runner_mode: str = "auto",
                headed: bool = False, page=None, **kwargs) -> dict:
        """Execute a test case.

        Args:
            case: TestCase to execute
            runner_mode: "pokb" | "vl" | "auto"
            headed: Whether to show browser window
            page: Playwright page (required for vl/pokb modes)

        Returns:
            Execution result dict
        """
        # Auto-select mode if not specified
        if runner_mode == "auto":
            runner_mode = self.select_runner_mode(case)
            logger.info(f"[Executor] Auto-selected mode: {runner_mode}")

        coverage = self.calculate_coverage(case)
        logger.info(f"[Executor] POKB coverage: {coverage:.0%}, mode: {runner_mode}")

        # Execute based on mode
        if runner_mode == "vl":
            result = self._run_with_vl(case, page, **kwargs)
        elif runner_mode == "pokb":
            result = self._run_with_pokb(case, page, **kwargs)
        else:
            result = self._run_with_vl(case, page, **kwargs)

        return {
            "case_id": case.case_id,
            "runner_mode": runner_mode,
            "pokb_coverage": coverage,
            "result": result,
        }

    def select_runner_mode(self, case: "TestCase") -> str:
        """Select runner mode based on POKB coverage.

        Returns: "pokb" | "vl"
        """
        coverage = self.calculate_coverage(case)
        if coverage > POKB_HIGH_THRESHOLD:
            return "pokb"
        else:
            return "vl"

    def calculate_coverage(self, case: "TestCase") -> float:
        """Calculate POKB coverage ratio."""
        if not case.test_steps:
            return 0.0

        covered = 0
        for step in case.test_steps:
            hint = getattr(step, "selector_hint", "")
            selector = getattr(step, "primary_selector", "")
            if (hint and self._pokb.get_selector(element_name=hint)) or selector:
                covered += 1

        return covered / len(case.test_steps)

    def _run_with_vl(self, case: "TestCase", page, **kwargs) -> "ExecutionResult":
        """Execute case using VL model for visual understanding."""
        from src.storage.case_model import ExecutionResult, StepResult

        steps = case.test_steps if isinstance(case.test_steps, list) else []
        step_results = []

        for step in steps:
            sn = getattr(step, 'step', 1)
            action = getattr(step, 'action', '')
            action_type = getattr(step, 'action_type', '')
            selector = getattr(step, 'primary_selector', '')
            data = getattr(step, 'data', '')

            logger.info(f"[VL] Step {sn}: {action[:50]}")

            try:
                # Try CSS selector first if available
                if selector and action_type == 'click':
                    try:
                        page.click(selector, timeout=3000)
                        step_results.append(StepResult(step=sn, result="通过"))
                        logger.info(f"[VL] Step {sn}: CSS click OK")
                        continue
                    except:
                        pass

                if selector and action_type == 'fill':
                    try:
                        page.fill(selector, data, timeout=3000)
                        step_results.append(StepResult(step=sn, result="通过"))
                        logger.info(f"[VL] Step {sn}: CSS fill OK")
                        continue
                    except:
                        pass

                # Fallback to VL model
                screenshot_b64 = self._take_screenshot_b64(page)
                vl_result = self._vl_action(page, action, action_type, screenshot_b64)

                if vl_result["success"]:
                    step_results.append(StepResult(step=sn, result="通过"))
                    logger.info(f"[VL] Step {sn}: VL action OK")
                else:
                    step_results.append(StepResult(step=sn, result="失败", error=vl_result.get("error", "")))
                    logger.warning(f"[VL] Step {sn}: VL action failed")

            except Exception as e:
                step_results.append(StepResult(step=sn, result="失败", error=str(e)[:100]))
                logger.error(f"[VL] Step {sn}: {e}")

        # Determine overall result
        passed = sum(1 for s in step_results if s.result == "通过")
        total = len(step_results)
        overall = "通过" if passed == total else "失败"

        return ExecutionResult(
            case_id=case.case_id,
            result=overall,
            step_results=step_results,
            runner_used="vl",
        )

    def _run_with_pokb(self, case: "TestCase", page, **kwargs) -> "ExecutionResult":
        """Execute case using POKB CSS selectors."""
        from src.storage.case_model import ExecutionResult, StepResult

        steps = case.test_steps if isinstance(case.test_steps, list) else []
        step_results = []

        for step in steps:
            sn = getattr(step, 'step', 1)
            action = getattr(step, 'action', '')
            action_type = getattr(step, 'action_type', '')
            selector = getattr(step, 'primary_selector', '')
            hint = getattr(step, 'selector_hint', '')
            data = getattr(step, 'data', '')

            # Try to get selector from POKB if not provided
            if not selector and hint:
                pokb_selector = self._pokb.get_selector(element_name=hint)
                if pokb_selector:
                    selector = pokb_selector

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
                step_results.append(StepResult(step=sn, result="失败", error=str(e)[:100]))

        passed = sum(1 for s in step_results if s.result == "通过")
        total = len(step_results)
        overall = "通过" if passed == total else "失败"

        return ExecutionResult(
            case_id=case.case_id,
            result=overall,
            step_results=step_results,
            runner_used="pokb",
        )

    def _take_screenshot_b64(self, page) -> str:
        """Take screenshot and return base64."""
        screenshot = page.screenshot()
        return base64.b64encode(screenshot).decode("utf-8")

    def _vl_action(self, page, action: str, action_type: str,
                   screenshot_b64: str) -> dict:
        """Use VL model to understand and execute action."""
        from urllib import request as url_request

        api_key = os.getenv("MIDSCENE_MODEL_API_KEY", "")
        base_url = os.getenv("MIDSCENE_MODEL_BASE_URL",
                             "https://ark.cn-beijing.volces.com/api/coding/v3")
        model = os.getenv("MIDSCENE_MODEL_NAME", "doubao-seed-2.0-pro")

        if not api_key:
            return {"success": False, "error": "No VL API key"}

        # Build prompt based on action type
        if action_type == 'click':
            prompt = f"请找到页面中'{action}'的位置，返回坐标格式：<point>x y</point>。如果找不到，回答 none。"
        elif action_type == 'fill':
            prompt = f"请找到页面中'{action}'对应的输入框位置，返回坐标格式：<point>x y</point>。如果找不到，回答 none。"
        elif action_type in ('assert', 'verify'):
            prompt = f"请判断页面是否满足：{action}。回答 true 或 false。"
        else:
            prompt = f"请描述页面当前状态，与'{action}'是否相关。"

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

        try:
            req = url_request.Request(
                f"{base_url}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {api_key}"},
                method="POST",
            )

            with url_request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                response = body["choices"][0]["message"]["content"]

            # Parse response
            if action_type in ('click', 'fill'):
                return self._parse_vl_click(page, response, action_type)
            else:
                passed = "true" in response.lower()
                return {"success": passed, "response": response}

        except Exception as e:
            return {"success": False, "error": str(e)[:100]}

    def _parse_vl_click(self, page, response: str, action_type: str) -> dict:
        """Parse VL response and execute click/fill."""
        # Try to extract coordinates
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

        return {"success": False, "error": f"No coordinates in response: {response[:50]}"}
