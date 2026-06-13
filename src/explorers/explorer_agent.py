"""Explorer Agent — orchestrates the exploration process with Playwright."""
from __future__ import annotations
import base64
import json
import os
import sys
import time
from typing import Optional
from loguru import logger

from src.explorers.graph_explorer import GraphExplorer
from src.explorers.page_analyzer import PageAnalyzer
from src.explorers.interaction_detector import InteractionDetector
from src.explorers.scope_controller import ScopeController
from src.explorers.retry_handler import RetryHandler
from src.explorers.diagnostic_handler import DiagnosticHandler
from src.explorers.models import ExplorationResult

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())


class ExplorerAgent:
    """Orchestrate autonomous page exploration with Playwright."""

    def __init__(self, headless: bool = True, login_timeout: int = 30):
        self.graph_explorer = GraphExplorer()
        self.page_analyzer = PageAnalyzer()
        self.interaction_detector = InteractionDetector()
        self.scope_controller = ScopeController()
        self.retry_handler = RetryHandler(max_retries=3)
        self.diagnostic_handler = DiagnosticHandler()
        self._visited_urls = set()
        self._headless = headless
        self._login_timeout = login_timeout  # seconds
        self._pw = None
        self._browser = None
        self._context = None

    def explore_url(self, url: str, module_name: str = "",
                    max_depth: int = 3) -> dict:
        """Start exploration from a URL."""
        logger.info(f"[ExplorerAgent] Starting exploration: {url}")
        self.scope_controller.max_depth = max_depth
        self.graph_explorer.graph.root_url = url
        self.retry_handler.reset()  # Reset retry counter

        # Start browser
        self._start_browser(url)

        try:
            # Take screenshot and analyze
            screenshot_b64 = self._take_screenshot(url)
            page_data = self._extract_page_data(url, screenshot_b64)
            analysis = self.page_analyzer.analyze_structure(page_data)

            # Add to graph
            self.graph_explorer.add_page(url, analysis.get("title", ""), depth=0)
            self._visited_urls.add(url)
            self.scope_controller.record_visit()

            # Detect interactions
            elements = page_data.get("elements", [])
            interactions = self.interaction_detector.detect_interactions(elements)
            dependencies = self.interaction_detector.detect_dependencies(interactions)

            # Generate scenarios using VL
            scenarios = self._generate_scenarios_with_vl(url, screenshot_b64, analysis)

            # Discover links
            links = self._discover_links(page_data)

            # Build result
            result = {
                "url": url,
                "module_name": module_name,
                "pages_visited": 1,
                "analysis": analysis,
                "interactions": interactions,
                "dependencies": dependencies,
                "scenarios": scenarios,
                "links": links,
                "screenshot_path": f"data/exploration_screenshots/explorer_{hash(url) % 10000}.png",
            }

            logger.info(f"[ExplorerAgent] Exploration complete: {url}")
            return result

        except Exception as e:
            # Diagnose the error
            diagnosis = self.diagnostic_handler.diagnose(str(e))
            logger.error(f"[ExplorerAgent] Exploration failed: {diagnosis['root_cause']}")

            # Check if should retry
            retry_rec = self.diagnostic_handler.get_retry_recommendation(diagnosis)
            if retry_rec["should_retry"] and self.retry_handler.should_retry():
                logger.info(f"[ExplorerAgent] Retrying in {retry_rec['delay']}s...")
                self.retry_handler.record_attempt(success=False, error=str(e))
                time.sleep(retry_rec["delay"])
                return self.explore_url(url, module_name, max_depth)

            self.retry_handler.record_attempt(success=False, error=str(e))
            raise

    def should_stop(self) -> bool:
        """Check if exploration should stop."""
        return not self.scope_controller.should_continue({})

    def diagnose_error(self, error_message: str) -> dict:
        """Diagnose an error message."""
        return self.diagnostic_handler.diagnose(error_message)

    def _start_browser(self, url: str):
        """Start Playwright browser."""
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self._headless)

        # Load auth state if available
        auth_path = "data/auth_state.json"
        ctx_kwargs = {"viewport": {"width": 1920, "height": 1080}}
        if os.path.exists(auth_path):
            try:
                with open(auth_path, 'r', encoding='utf-8') as f:
                    ctx_kwargs["storage_state"] = json.load(f)
            except (FileNotFoundError, json.JSONDecodeError, KeyError):
                pass

        self._context = self._browser.new_context(**ctx_kwargs)

        # Navigate to URL
        page = self._context.new_page()
        logger.info(f"[ExplorerAgent] Navigating to: {url}")

        try:
            page.goto(url, wait_until="load", timeout=30000)
        except Exception as e:
            logger.warning(f"[ExplorerAgent] Navigation failed: {e}")
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=15000)
            except Exception:
                logger.error(f"[ExplorerAgent] Cannot reach URL: {url}")
                raise

        page.wait_for_timeout(3000)

        # Check if redirected to login page
        current_url = page.url
        if '/auth/login' in current_url or '/auth/qrcode-login' in current_url:
            logger.info(f"[ExplorerAgent] Redirected to login: {current_url}")
            self._handle_login(page, url)
        else:
            logger.info("[ExplorerAgent] Already logged in")

    def _handle_login(self, page, target_url: str):
        """Handle login by navigating to manual login page.

        Detects login redirect and navigates to the appropriate login page.
        """
        import time

        current_url = page.url

        # Determine login page based on redirect URL
        if '/auth/qrcode-login' in current_url:
            # TianXuan: redirected to QR code login, switch to manual login
            base_url = target_url.split('#')[0] if '#' in target_url else target_url
            login_url = f"{base_url}/#/auth/login"
            logger.info(f"[ExplorerAgent] Switching to manual login: {login_url}")
        elif '/auth/login' in current_url:
            # Already on manual login page
            login_url = current_url.split('?')[0]  # Remove query params
        else:
            # Unknown login page, try common patterns
            base_url = target_url.split('#')[0] if '#' in target_url else target_url
            login_url = f"{base_url}/#/auth/login"

        # Navigate to login page
        if '/auth/login' not in page.url:
            logger.info(f"[ExplorerAgent] Navigating to login: {login_url}")
            page.goto(login_url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2000)

        print("\n" + "=" * 60)
        print("  >>> 请在浏览器中完成登录 <<<")
        print("  >>> 滑动验证码 + 输入账号密码 <<<")
        print(f"  >>> 你有 {self._login_timeout} 秒时间 <<<")
        print("=" * 60)

        # Wait for login (configurable timeout)
        start_time = time.time()
        while time.time() - start_time < self._login_timeout:
            current_url = page.url
            # Check if login successful (redirected away from login page)
            if '/auth/login' not in current_url and '/auth/qrcode-login' not in current_url:
                logger.info("[ExplorerAgent] Login detected!")
                # Save auth state
                try:
                    storage_state = self._context.storage_state()
                    auth_path = "data/auth_state.json"
                    with open(auth_path, 'w', encoding='utf-8') as f:
                        json.dump(storage_state, f, ensure_ascii=False, indent=2)
                    logger.info("[ExplorerAgent] Auth state saved")
                except Exception as e:
                    logger.warning(f"[ExplorerAgent] Failed to save auth state: {e}")

                # Navigate to target URL
                page.goto(target_url, wait_until="load", timeout=30000)
                page.wait_for_timeout(3000)
                return

            time.sleep(2)

        logger.warning("[ExplorerAgent] Login timeout")
        # Try to navigate to target anyway
        page.goto(target_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    def _stop_browser(self):
        """Stop Playwright browser."""
        try:
            if self._browser:
                self._browser.close()
            if self._pw:
                self._pw.stop()
        except:
            pass

    def _take_screenshot(self, url: str) -> str:
        """Take screenshot of page and return base64."""
        if not self._context:
            return ""

        page = self._context.pages[0] if self._context.pages else None
        if not page:
            return ""

        try:
            screenshot = page.screenshot()

            # Save screenshot
            os.makedirs("data/exploration_screenshots", exist_ok=True)
            screenshot_path = f"data/exploration_screenshots/explorer_{hash(url) % 10000}.png"
            with open(screenshot_path, 'wb') as f:
                f.write(screenshot)

            return base64.b64encode(screenshot).decode("utf-8")
        except Exception as e:
            logger.error(f"[ExplorerAgent] Screenshot failed: {e}")
            return ""

    def _extract_page_data(self, url: str, screenshot_b64: str) -> dict:
        """Extract page data from URL using Playwright."""
        if not self._context:
            return {"url": url, "title": "", "elements": [], "dom_snapshot": ""}

        page = self._context.pages[0] if self._context.pages else None
        if not page:
            return {"url": url, "title": "", "elements": [], "dom_snapshot": ""}

        try:
            # Get title
            title = page.title()

            # Extract elements using JavaScript
            elements = self._extract_elements(page)

            # Get DOM snapshot (truncated)
            dom_snapshot = page.content()
            if len(dom_snapshot) > 10000:
                dom_snapshot = dom_snapshot[:10000] + "... (truncated)"

            return {
                "url": url,
                "title": title,
                "elements": elements,
                "dom_snapshot": dom_snapshot,
            }
        except Exception as e:
            logger.error(f"[ExplorerAgent] Page data extraction failed: {e}")
            return {"url": url, "title": "", "elements": [], "dom_snapshot": ""}

    def _extract_elements(self, page) -> list[dict]:
        """Extract interactive elements from page."""
        js_code = """() => {
            const elements = [];
            const seen = new Set();
            const selectors = [
                'button', 'a[href]', 'input', 'select', 'textarea',
                '[role="button"]', '[data-testid]', '[aria-label]',
                '.ant-btn', '.ant-select', '.ant-input',
                '.ant-menu-item', '.ant-tabs-tab',
                '.ant-table', '.ant-pagination',
                'th', 'td',
            ];
            for (const selector of selectors) {
                try {
                    document.querySelectorAll(selector).forEach(e => {
                        if (e.offsetParent === null && e.tagName !== 'BODY') return;
                        if (e.offsetWidth === 0 && e.offsetHeight === 0) return;
                        let name = e.getAttribute('aria-label')
                            || e.getAttribute('data-testid')
                            || e.placeholder
                            || (e.innerText && e.innerText.trim().length < 40 ? e.innerText.trim() : '')
                            || e.value
                            || e.name
                            || e.id || '';
                        if (name && !seen.has(name) && name.length > 0 && name.length < 50) {
                            seen.add(name);
                            let type = 'other';
                            if (e.tagName === 'BUTTON' || e.getAttribute('role') === 'button') type = 'button';
                            else if (e.tagName === 'INPUT' || e.tagName === 'TEXTAREA') type = 'input';
                            else if (e.tagName === 'SELECT') type = 'select';
                            else if (e.tagName === 'A') type = 'link';
                            else if (e.tagName === 'TABLE' || e.classList.contains('ant-table')) type = 'table';
                            else if (e.tagName === 'TH' || e.tagName === 'TD') type = 'table_cell';
                            else if (e.classList.contains('ant-pagination')) type = 'pagination';
                            elements.push({name: name, type: type});
                        }
                    });
                } catch(ex) {}
            }

            // Also get page structure info
            const tables = document.querySelectorAll('table, .ant-table');
            const inputs = document.querySelectorAll('input, select, textarea');
            const buttons = document.querySelectorAll('button, [role="button"]');

            return {
                elements: elements.slice(0, 50),
                stats: {
                    tables: tables.length,
                    inputs: inputs.length,
                    buttons: buttons.length,
                    total: elements.length
                }
            };
        }"""

        try:
            result = page.evaluate(js_code)
            if isinstance(result, dict):
                return result.get("elements", [])
            return result if isinstance(result, list) else []
        except Exception as e:
            logger.warning(f"[ExplorerAgent] Element extraction failed: {e}")
            return []

    def _generate_scenarios_with_vl(self, url: str, screenshot_b64: str,
                                    analysis: dict) -> list[dict]:
        """Generate test scenarios using VL model."""
        if not screenshot_b64:
            return []

        try:
            from urllib import request as url_request

            api_key = os.getenv("MIDSCENE_MODEL_API_KEY", "")
            if not api_key:
                logger.warning("[ExplorerAgent] No VL API key")
                return []

            base_url = os.getenv("MIDSCENE_MODEL_BASE_URL",
                                 "https://ark.cn-beijing.volces.com/api/coding/v3")
            model = os.getenv("MIDSCENE_MODEL_NAME", "doubao-seed-2.0-pro")

            # Better prompt with more context
            prompt = f"""你是一位测试工程师。请基于这个页面的截图，设计 2-3 个测试场景。

页面信息:
- URL: {url}
- 标题: {analysis.get('title', '')}
- 页面类型: {analysis.get('page_type', '')}
- 发现 {analysis.get('element_count', 0)} 个交互元素

请设计以下场景:
1. 一个正向流程场景（核心功能完整操作流程）
2. 一个搜索/筛选场景（如果有搜索框）
3. 一个异常处理场景（如果可以触发错误）

每个场景 5-8 个连续步骤，步骤之间有逻辑关联。

请严格按照以下 JSON 格式输出，不要添加其他文字:
```json
{{
  "scenarios": [
    {{
      "name": "场景名称",
      "priority": "P0",
      "description": "场景描述",
      "steps": [
        {{"step": 1, "action": "具体操作", "action_type": "click/fill/wait/assert", "expected": "预期结果"}}
      ]
    }}
  ]
}}
```"""

            payload = {
                "model": model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"}},
                        {"type": "text", "text": prompt}
                    ]
                }],
                "max_tokens": 2048,
                "temperature": 0.3,
            }

            req = url_request.Request(
                f"{base_url}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {api_key}"},
                method="POST",
            )

            with url_request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                response = body["choices"][0]["message"]["content"]

            logger.info(f"[ExplorerAgent] VL response length: {len(response)}")

            # Parse response with multiple fallback strategies
            scenarios = self._parse_vl_scenarios(response)
            if scenarios:
                logger.info(f"[ExplorerAgent] Parsed {len(scenarios)} scenarios from VL")
            return scenarios

        except Exception as e:
            logger.error(f"[ExplorerAgent] VL scenario generation failed: {e}")
            return []

    def _parse_vl_scenarios(self, response: str) -> list[dict]:
        """Parse VL response into scenarios list."""
        import re

        # Strategy 1: Direct JSON parse
        try:
            parsed = json.loads(response)
            return parsed.get("scenarios", [])
        except:
            pass

        # Strategy 2: Extract JSON from markdown code block
        code_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', response, re.DOTALL)
        if code_match:
            try:
                parsed = json.loads(code_match.group(1))
                return parsed.get("scenarios", [])
            except:
                pass

        # Strategy 3: Extract JSON object from text
        json_match = re.search(r'\{[\s\S]*\}', response)
        if json_match:
            json_str = json_match.group(0)
            # Try direct parse
            try:
                parsed = json.loads(json_str)
                return parsed.get("scenarios", [])
            except:
                # Try to fix common JSON issues
                json_str = json_str.replace('\n', ' ').replace('\r', '')
                json_str = re.sub(r',\s*}', '}', json_str)
                json_str = re.sub(r',\s*]', ']', json_str)
                # Remove trailing commas before closing brackets
                json_str = re.sub(r',(\s*[}\]])', r'\1', json_str)
                try:
                    parsed = json.loads(json_str)
                    return parsed.get("scenarios", [])
                except Exception as e:
                    logger.warning(f"[ExplorerAgent] JSON fix failed: {e}")

        # Strategy 4: Try to extract scenarios from plain text
        scenarios = []
        scenario_matches = re.findall(r'场景\d*[：:]\s*(.+?)(?=场景\d*[：:]|$)', response, re.DOTALL)
        for i, match in enumerate(scenario_matches[:3]):
            lines = match.strip().split('\n')
            name = lines[0].strip() if lines else f"场景{i+1}"
            steps = []
            for line in lines[1:]:
                step_match = re.match(r'\d+[.、）]\s*(.+)', line)
                if step_match:
                    steps.append({
                        "step": len(steps) + 1,
                        "action": step_match.group(1).strip(),
                        "action_type": "click",
                        "expected": ""
                    })
            if steps:
                scenarios.append({
                    "name": name,
                    "priority": "P1",
                    "description": name,
                    "steps": steps
                })

        return scenarios

    def _discover_links(self, page_data: dict) -> list[str]:
        """Discover links to other pages."""
        # Placeholder - real implementation parses DOM
        return []
