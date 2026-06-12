"""ExplorerHandler — autonomous page exploration and test point discovery.

Workflow:
1. Page snapshot (screenshot + DOM + a11y tree)
2. Element discovery (VL model analysis)
3. Test point design (LLM)
4. Deep exploration (recursive)
5. Output exploration report
"""
from __future__ import annotations
from typing import Optional, TYPE_CHECKING
from loguru import logger

if TYPE_CHECKING:
    from src.agents.test_agent import TestAgent
    from src.drivers.pokb import PageObjectKB
    from src.knowledge.rag_engine import RAGEngine
    from src.storage.exploration_store import ExplorationStore
    from src.agents.context_manager import PageState


class ExplorerHandler:
    """Handle autonomous page exploration mode."""

    def __init__(
        self,
        agent: "TestAgent",
        pokb: "PageObjectKB",
        rag_engine: "RAGEngine",
        exploration_store: "ExplorationStore",
        session_manager=None,
    ):
        self._agent = agent
        self._pokb = pokb
        self._rag_engine = rag_engine
        self._exploration_store = exploration_store
        self._session_manager = session_manager
        self._context = None  # Set before exploration

    def explore(self, url: str, module_name: str,
                max_depth: int = 3, runner_mode: str = "auto") -> dict:
        """Run autonomous exploration on a page.

        Args:
            url: Target page URL
            module_name: Module name for context
            max_depth: Maximum recursion depth
            runner_mode: Execution mode for any actions

        Returns:
            ExplorationReport dict
        """
        from src.agents.context_manager import ContextManager

        self._context = ContextManager()
        logger.info(f"[Explorer] Starting exploration: {module_name} @ {url}")

        # Step 1: Take page snapshot
        page_state = self._take_snapshot(url)
        self._context.set_current_page(page_state)

        # Step 2: Discover elements
        elements = self.discover_elements(page_state)
        logger.info(f"[Explorer] Discovered {len(elements)} elements")

        # Step 3: Design test points via LLM
        test_points = self._design_test_points(module_name, elements)
        logger.info(f"[Explorer] Designed {len(test_points)} test points")

        # Step 4: Design scenarios (continuous flows with assertions)
        scenarios = self._design_scenarios(
            module_name=module_name,
            url=url,
            page_title=page_state.title,
            elements=elements,
        )
        logger.info(f"[Explorer] Designed {len(scenarios)} scenarios")

        # Step 5: Deep exploration (recursive)
        page_graph = self._explore_recursive(url, module_name, max_depth, 0)

        # Step 6: Build suggested cases from scenarios
        suggested_cases = self._build_suggested_cases_from_scenarios(scenarios, module_name)

        # Step 7: Build POKB update suggestions
        pokb_updates = self._suggest_pokb_updates(elements, url)

        # Save report
        import json
        report_id = self.save_report(
            module_name=module_name,
            url=url,
            page_graph=json.dumps(page_graph, ensure_ascii=False),
            test_points=json.dumps(test_points, ensure_ascii=False),
            suggested_cases=json.dumps(suggested_cases, ensure_ascii=False),
            pokb_updates=json.dumps(pokb_updates, ensure_ascii=False),
        )

        return {
            "report_id": report_id,
            "module_name": module_name,
            "url": url,
            "pages_visited": len(set(self._context.page_graph.keys())) + 1,
            "test_points": test_points,
            "scenarios": scenarios,
            "suggested_cases": suggested_cases,
            "pokb_updates": pokb_updates,
            "page_graph": page_graph,
        }

    def discover_elements(self, page_state: "PageState") -> list[dict]:
        """Discover interactive elements from page state.

        Returns:
            List of element dicts with name, type, selector
        """
        elements = []
        for elem_name in page_state.elements:
            elements.append({
                "name": elem_name,
                "type": self._infer_element_type(elem_name),
                "selector": self._pokb.get_selector(
                    page_url=page_state.url,
                    element_name=elem_name
                ) if self._pokb else "",
            })
        return elements

    def record_transition(self, source: str, target: str, action: str):
        """Record a page transition."""
        if self._context:
            self._context.add_page_transition(source, target, action)

    def get_page_graph(self) -> dict:
        """Get the current page transition graph."""
        if self._context:
            return self._context.page_graph
        return {}

    def save_report(self, module_name: str, url: str,
                    page_graph: str, test_points: str,
                    suggested_cases: str, pokb_updates: str) -> int:
        """Save exploration report to store."""
        return self._exploration_store.insert(
            module_name=module_name,
            url=url,
            page_graph=page_graph,
            test_points=test_points,
            suggested_cases=suggested_cases,
            pokb_updates=pokb_updates,
        )

    def calculate_pokb_coverage(self, steps: list[dict]) -> float:
        """Calculate POKB coverage ratio for a set of steps.

        Args:
            steps: List of step dicts with 'selector_hint' key

        Returns:
            Coverage ratio (0.0 - 1.0)
        """
        if not steps:
            return 0.0

        covered = 0
        for step in steps:
            hint = step.get("selector_hint", "")
            if hint and self._pokb.get_selector(element_name=hint):
                covered += 1

        return covered / len(steps)

    def _take_snapshot(self, url: str) -> "PageState":
        """Take a page snapshot using Playwright (screenshot + DOM + elements).

        Uses SessionManager if available, otherwise launches standalone browser.
        """
        from src.agents.context_manager import PageState
        import os
        import sys
        import asyncio
        import tempfile

        # Ensure ProactorEventLoop on Windows
        if sys.platform == 'win32':
            if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
                try:
                    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
                except Exception:
                    pass

        page = None
        pw = None
        browser = None

        try:
            from playwright.sync_api import sync_playwright

            if self._session_manager and self._session_manager.is_started:
                # Use existing SessionManager (reuses logged-in browser)
                from src.drivers.session_manager import ExecutionSession
                session = ExecutionSession(
                    cdp_endpoint=self._session_manager.cdp_endpoint,
                    auth_state=self._session_manager.load_auth_state(),
                    viewport={"width": 1920, "height": 1080},
                )
                page = session.new_page()
            else:
                # Launch standalone browser
                pw = sync_playwright().start()
                browser = pw.chromium.launch(headless=True)
                context = browser.new_context(
                    viewport={"width": 1920, "height": 1080}
                )
                # Load auth state if available
                auth_path = "data/auth_state.json"
                if os.path.exists(auth_path):
                    import json
                    auth_state = json.loads(
                        open(auth_path, 'r', encoding='utf-8').read()
                    )
                    context = browser.new_context(
                        viewport={"width": 1920, "height": 1080},
                        storage_state=auth_state,
                    )
                page = context.new_page()

            # Navigate to URL (use 'load' not 'networkidle' for TianXuan SPA)
            logger.info(f"[Explorer] Navigating to: {url}")
            page.goto(url, wait_until="load", timeout=30000)
            page.wait_for_timeout(3000)  # Wait for SPA render

            # Take screenshot
            screenshot_dir = "data/exploration_screenshots"
            os.makedirs(screenshot_dir, exist_ok=True)
            screenshot_path = os.path.join(screenshot_dir, f"snapshot_{hash(url) % 10000}.png")
            page.screenshot(path=screenshot_path, full_page=False)
            logger.info(f"[Explorer] Screenshot saved: {screenshot_path}")

            # Get page title
            title = page.title()
            logger.info(f"[Explorer] Page title: {title}")

            # Extract interactive elements via JavaScript
            elements = self._extract_interactive_elements(page)
            logger.info(f"[Explorer] Extracted {len(elements)} interactive elements")

            # Get DOM snapshot (truncated)
            dom_snapshot = page.content()
            if len(dom_snapshot) > 10000:
                dom_snapshot = dom_snapshot[:10000] + "... (truncated)"

            return PageState(
                url=url,
                title=title,
                elements=elements,
                screenshot_path=screenshot_path,
                dom_snapshot=dom_snapshot,
            )

        except Exception as e:
            logger.error(f"[Explorer] Snapshot failed: {e}")
            return PageState(url=url, title="", elements=[])

        finally:
            # Cleanup
            try:
                if page:
                    page.close()
            except Exception:
                pass
            try:
                if browser:
                    browser.close()
            except Exception:
                pass
            try:
                if pw:
                    pw.stop()
            except Exception:
                pass

    def _infer_element_type(self, name: str) -> str:
        """Infer element type from name."""
        type_keywords = {
            "button": ["按钮", "btn", "提交", "取消", "确定"],
            "input": ["输入框", "搜索框", "输入"],
            "link": ["链接", "跳转"],
            "select": ["下拉", "选择"],
            "checkbox": ["复选", "勾选"],
        }
        name_lower = name.lower()
        for elem_type, keywords in type_keywords.items():
            if any(kw in name_lower for kw in keywords):
                return elem_type
        return "button"  # Default

    def _design_test_points(self, module_name: str,
                            elements: list[dict]) -> list[dict]:
        """Design test points from discovered elements using LLM.

        Args:
            module_name: Module name for context
            elements: List of discovered interactive elements

        Returns:
            List of test point dicts
        """
        import yaml
        from pathlib import Path
        from src.ai.llm_client import LLMClient

        # Load prompt template
        template_path = Path(__file__).parent.parent.parent / "prompts" / "test_point_design.yaml"
        if not template_path.exists():
            logger.warning(f"[Explorer] Template not found: {template_path}")
            return []

        with open(template_path, 'r', encoding='utf-8') as f:
            template = yaml.safe_load(f)

        system = template.get("system", "")
        user_template = template.get("user_prompt_template", "")

        # Build element description for the prompt
        element_desc = "\n".join([
            f"- {e['name']} ({e['type']})" for e in elements[:30]
        ])

        # Build user prompt
        user_prompt = user_template.format(
            module_name=module_name,
            project_name="示例平台",
            scope="基于页面探索发现的交互元素",
            context=f"页面发现的交互元素:\n{element_desc}",
            review_feedback="无（首次探索）",
            requirement_review="无（基于页面元素推导）",
            user_responses="无",
            existing_cases="无",
        )

        # Call LLM
        try:
            llm = LLMClient()
            response = llm.chat(
                system=system,
                user=user_prompt,
                temperature=0.3,
                max_tokens=8192,
            )

            # Parse response
            parsed = self._parse_llm_response(response)
            test_points = parsed.get("test_points", [])

            logger.info(f"[Explorer] LLM designed {len(test_points)} test points")
            return test_points

        except Exception as e:
            logger.error(f"[Explorer] LLM test point design failed: {e}")
            return []

    def _design_scenarios(self, module_name: str, url: str,
                          page_title: str, elements: list[dict]) -> list[dict]:
        """Design scenario-based test cases using LLM.

        Each scenario is a continuous flow of 5-10 steps with assertions.

        Returns:
            List of scenario dicts with steps
        """
        import yaml
        from pathlib import Path
        from src.ai.llm_client import LLMClient

        # Load scenario generation template
        template_path = Path(__file__).parent.parent.parent / "prompts" / "scenario_generation.yaml"
        if not template_path.exists():
            logger.warning(f"[Explorer] Scenario template not found: {template_path}")
            return []

        with open(template_path, 'r', encoding='utf-8') as f:
            template = yaml.safe_load(f)

        system = template.get("system", "")
        user_template = template.get("user_prompt_template", "")

        # Build element description
        elements_list = "\n".join([
            f"- {e['name']} ({e['type']})" for e in elements[:30]
        ])

        # Build user prompt
        user_prompt = user_template.format(
            module_name=module_name,
            url=url,
            page_title=page_title,
            elements_list=elements_list,
        )

        # Call LLM
        try:
            llm = LLMClient()
            response = llm.chat(
                system=system,
                user=user_prompt,
                temperature=0.3,
                max_tokens=8192,
            )

            # Parse response
            parsed = self._parse_llm_response(response)
            scenarios = parsed.get("scenarios", [])

            logger.info(f"[Explorer] LLM designed {len(scenarios)} scenarios")
            return scenarios

        except Exception as e:
            logger.error(f"[Explorer] LLM scenario design failed: {e}")
            return []

    def _parse_llm_response(self, response: str) -> dict:
        """Parse LLM JSON response, handling common formatting issues."""
        import json
        import re

        # Try direct JSON parse
        try:
            return json.loads(response)
        except json.JSONDecodeError:
            pass

        # Try extracting from markdown code block
        code_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', response, re.DOTALL)
        if code_match:
            try:
                return json.loads(code_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try finding JSON object in text
        json_match = re.search(r'\{[\s\S]*\}', response)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        return {"test_points": []}

    def _explore_recursive(self, url: str, module_name: str,
                           max_depth: int, current_depth: int) -> dict:
        """Recursively explore sub-pages."""
        if current_depth >= max_depth:
            return self._context.page_graph if self._context else {}
        return self._context.page_graph if self._context else {}

    def _build_suggested_cases(self, test_points: list[dict],
                               module_name: str) -> list[dict]:
        """Build suggested test cases from test points.

        Converts test points into executable test case format.
        """
        cases = []
        for tp in test_points:
            case = {
                "sub_function": tp.get("target", ""),
                "test_item": tp.get("description", ""),
                "priority": tp.get("priority_hint", "P2"),
                "preconditions": f"已登录系统，已进入{module_name}页面",
                "expected_result": tp.get("expected_behavior", ""),
                "module_path": module_name,
                "scenario_type": tp.get("scenario_type", ""),
                "remark": f"Test Point: {tp.get('id', '')}",
            }
            cases.append(case)
        return cases

    def _build_suggested_cases_from_scenarios(self, scenarios: list[dict],
                                               module_name: str) -> list[dict]:
        """Build suggested test cases from scenarios.

        Each scenario becomes a test case with multiple steps.
        """
        cases = []
        for scenario in scenarios:
            steps = []
            for s in scenario.get("steps", []):
                steps.append({
                    "step": s.get("step", 1),
                    "action": s.get("action", ""),
                    "action_type": s.get("action_type", ""),
                    "target": s.get("target", ""),
                    "data": s.get("data", ""),
                    "expected": s.get("expected", ""),
                })

            case = {
                "sub_function": scenario.get("name", ""),
                "test_item": scenario.get("name", ""),
                "priority": scenario.get("priority", "P2"),
                "preconditions": scenario.get("preconditions", f"已登录系统，已进入{module_name}页面"),
                "test_steps": steps,
                "expected_result": scenario.get("expected_result", ""),
                "module_path": module_name,
                "scenario_type": "scenario",
                "remark": scenario.get("description", ""),
            }
            cases.append(case)
        return cases

    def _suggest_pokb_updates(self, elements: list[dict],
                              url: str) -> list[dict]:
        """Suggest POKB updates for discovered elements."""
        updates = []
        for elem in elements:
            if not elem.get("selector"):
                updates.append({
                    "action": "add",
                    "page_url": url,
                    "element_name": elem["name"],
                    "element_type": elem["type"],
                    "reason": "Element not in POKB",
                })
        return updates

    def _extract_interactive_elements(self, page) -> list[str]:
        """Extract interactive element names from the page using JavaScript.

        Returns:
            List of human-readable element names
        """
        js_code = """
        () => {
            const elements = [];
            const seen = new Set();

            // Interactive selectors
            const selectors = [
                'button', 'a[href]', 'input', 'select', 'textarea',
                '[role="button"]', '[role="link"]', '[role="tab"]',
                '[role="menuitem"]', '[role="menuitemcheckbox"]',
                '[data-testid]', '[aria-label]',
                '.ant-btn', '.ant-select', '.ant-input',
                '.ant-menu-item', '.ant-tabs-tab',
            ];

            for (const selector of selectors) {
                try {
                    const elems = document.querySelectorAll(selector);
                    for (const elem of elems) {
                        // Skip hidden elements
                        if (elem.offsetParent === null && elem.tagName !== 'BODY') continue;
                        if (elem.offsetWidth === 0 && elem.offsetHeight === 0) continue;

                        // Get readable name
                        let name = '';
                        if (elem.getAttribute('aria-label')) {
                            name = elem.getAttribute('aria-label');
                        } else if (elem.getAttribute('data-testid')) {
                            name = elem.getAttribute('data-testid');
                        } else if (elem.placeholder) {
                            name = elem.placeholder;
                        } else if (elem.innerText && elem.innerText.trim().length < 50) {
                            name = elem.innerText.trim();
                        } else if (elem.value) {
                            name = elem.value;
                        } else if (elem.name) {
                            name = elem.name;
                        } else if (elem.id) {
                            name = elem.id;
                        }

                        if (name && !seen.has(name) && name.length > 0 && name.length < 50) {
                            seen.add(name);
                            elements.push(name);
                        }
                    }
                } catch (e) {
                    // Skip invalid selectors
                }
            }

            return elements.slice(0, 50);  // Limit to 50 elements
        }
        """

        try:
            result = page.evaluate(js_code)
            return result if isinstance(result, list) else []
        except Exception as e:
            logger.warning(f"[Explorer] Element extraction failed: {e}")
            return []

    def _save_cases_to_store(self, suggested_cases: list[dict],
                             module_name: str) -> list[str]:
        """Save suggested cases to CaseStore.

        Args:
            suggested_cases: List of case dicts from exploration
            module_name: Module name

        Returns:
            List of saved case IDs
        """
        from src.storage.case_store import CaseStore
        from src.storage.case_model import TestCase, TestStep
        from pathlib import Path

        db_path = str(Path(__file__).parent.parent.parent / "data" / "platform.db")
        case_store = CaseStore(db_path=db_path)

        saved_ids = []
        for case_data in suggested_cases:
            try:
                # Build test steps
                steps = [
                    TestStep(
                        step=1,
                        action=case_data.get("test_item", ""),
                        data="",
                        expected=case_data.get("expected_result", ""),
                        selector_hint="",
                        primary_selector="",
                        fallback_selectors="",
                        element_type="",
                        action_type="",
                    )
                ]

                # Create TestCase
                case = TestCase(
                    sub_function=case_data.get("sub_function", ""),
                    test_item=case_data.get("test_item", ""),
                    priority=case_data.get("priority", "P2"),
                    preconditions=case_data.get("preconditions", f"已登录系统，已进入{module_name}页面"),
                    test_steps=steps,
                    expected_result=case_data.get("expected_result", ""),
                    module_path=module_name,
                    case_type="功能测试",
                    source_type="AI探索生成",
                    review_status="待评审",
                    scenario_type=case_data.get("scenario_type", ""),
                    remark=f"Auto-generated from exploration",
                )

                case_id = case_store.insert(case)
                saved_ids.append(case_id)
                logger.info(f"[Explorer] Saved case: {case_id}")

            except Exception as e:
                logger.error(f"[Explorer] Failed to save case: {e}")
                continue

        case_store.close()
        return saved_ids
