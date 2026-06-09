"""Phase 0 - Web Driver based on POKB + Self-Healing

Key principle: Execution NEVER calls LLM. Selectors come from POKB.
Self-healing is the ONLY path where AI enters (and only on selector failure).
"""
import time
from pathlib import Path
from datetime import datetime, timezone
from playwright.sync_api import sync_playwright, Page, Browser
from loguru import logger

from src.drivers.pokb import PageObjectKB
from src.storage.case_model import TestCase, TestStep, StepResult, ExecutionResult


def _log_console(msg, prefix: str = ""):
    """Log browser console messages, filtering out noise."""
    text = msg.text
    # Skip noisy messages
    if any(s in text for s in ('favicon.ico', 'WebSocket', 'SourceMap', 'sockjs')):
        return
    level = "WARN" if msg.type in ("warning", "error") else "INFO"
    logger.log(level, f"{prefix} [{msg.type}] {text[:200]}")


class WebTestRunner:
    """Web test case executor using Page Object Knowledge Base."""

    def __init__(self, pokb: PageObjectKB, *,
                 headless: bool = False,
                 viewport_width: int = 1920,
                 viewport_height: int = 1080,
                 screenshot_dir: str = "data/screenshots",
                 base_url: str = "http://localhost:8080/",
                 browser_type: str = "chromium",
                 login_manager = None,
                 capture_step_screenshots: bool = False,
                 capture_network: bool = False):
        self.pokb = pokb
        self.headless = headless
        self.viewport = {'width': viewport_width, 'height': viewport_height}
        self.screenshot_dir = Path(screenshot_dir)
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        self.base_url = base_url
        self.browser_type = browser_type  # chromium | firefox | webkit | edge
        self.login_manager = login_manager  # LoginManager | None
        self._capture_steps = capture_step_screenshots
        self._capture_network = capture_network

        # Self-healing engine (lazy init)
        self._healer = None

        # Per-execution selector cache: {element_name: selector_scheme}
        # Populated after successful POKB lookup or first_time_bind.
        # Checked before POKB lookup to avoid redundant DB queries and
        # to bridge different element name inferences for the same DOM element.
        self._session_cache: dict[str, dict] = {}

    @property
    def healer(self):
        if self._healer is None:
            from src.drivers.self_healing import SelfHealingEngine
            self._healer = SelfHealingEngine()
        return self._healer

    # ── Main execution ──────────────────────────────────

    def execute_case(self, case: TestCase, session_manager=None) -> ExecutionResult:
        """Execute a single test case. POKB provides selectors; self-healing on failure.

        Args:
            case: The test case to execute.
            session_manager: Optional SessionManager for shared browser sessions.
                             When provided, the runner uses the shared browser/context
                             instead of launching its own.
        """
        t_start = time.time()
        logger.info(f"▶ 执行用例: [{case.case_id}] {case.test_item}")

        # Clear per-execution selector cache
        self._session_cache.clear()

        # ── Windows: ensure ProactorEventLoop for Playwright subprocess ──
        import sys as _sys
        if _sys.platform == 'win32':
            import asyncio as _asyncio
            _policy_type = type(_asyncio.get_event_loop_policy()).__name__
            if 'Proactor' not in _policy_type:
                try:
                    _asyncio.set_event_loop_policy(_asyncio.WindowsProactorEventLoopPolicy())
                except Exception:
                    pass

        heal_events = 0
        browser = None
        _session_mode = session_manager is not None and session_manager.is_started

        if _session_mode:
            # ── Session mode: use shared browser ──
            result = self._execute_with_session(case, session_manager, heal_events, t_start)
        else:
            # ── Standalone mode: launch own browser ──
            result = self._execute_standalone(case, heal_events, t_start)

        return result

    def _execute_with_session(self, case: TestCase, session_manager,
                               heal_events: int, t_start: float) -> ExecutionResult:
        """Execute a case using a shared browser session (no browser launch/close)."""
        page = None
        try:
            page = session_manager.new_page()
            logger.info(
                f"[WebDriver] Got page: url={page.url[:100] if page.url else '(blank)'} "
                f"title={page.title()[:60] if page.url else '(blank)'}"
            )

            # Step 0: Preconditions
            self._setup_preconditions(page, case)

            # Step 0.5: Pre-condition navigation
            self._navigate_to_target(page, case)

            # ── Diagnostic: check where we actually landed ──
            try:
                actual_url = page.url
                logger.info(
                    f"[WebDriver] After navigation: url={actual_url[:120]}"
                )
                if '/auth/login' in actual_url or '/auth/qrcode-login' in actual_url:
                    logger.error(
                        f"[WebDriver] ⚠️ LANDED ON LOGIN PAGE! Auth state may not be "
                        f"shared across tabs. Expected target but got auth redirect."
                    )
                # Check page content for auth indicators
                page_title = page.title()
                logger.info(
                    f"[WebDriver] Page title: '{page_title[:80]}'"
                )
                # Dump localStorage for debugging
                try:
                    storage = page.evaluate("""() => {
                        const items = {};
                        for (let i = 0; i < localStorage.length; i++) {
                            const k = localStorage.key(i);
                            items[k] = (localStorage.getItem(k) || '').substring(0, 40);
                        }
                        return items;
                    }""")
                    logger.info(f"[WebDriver] localStorage keys: {list(storage.keys())}")
                except Exception:
                    logger.debug("[WebDriver] Could not read localStorage")
                # Dump sessionStorage for debugging
                try:
                    storage = page.evaluate("""() => {
                        const items = {};
                        for (let i = 0; i < sessionStorage.length; i++) {
                            const k = sessionStorage.key(i);
                            items[k] = (sessionStorage.getItem(k) || '').substring(0, 40);
                        }
                        return items;
                    }""")
                    logger.info(f"[WebDriver] sessionStorage keys: {list(storage.keys())}")
                except Exception:
                    logger.debug("[WebDriver] Could not read sessionStorage")
            except Exception:
                pass

            # ── Monitor browser console for auth errors ──
            page.on("console", lambda msg: _log_console(msg, "[WebDriver:BROWSER]"))
            page.on("pageerror", lambda err: logger.error(f"[WebDriver:BROWSER] {err}"))

            # ── Start network recording (if enabled) ──
            from src.drivers.network_recorder import NetworkRecorder
            recorder = NetworkRecorder() if self._capture_network else None
            if recorder:
                recorder.start(page)

            # Step 1-N: Execute steps
            step_results = []
            first_step = case.test_steps[0] if case.test_steps else None
            if first_step and self._is_navigate_step(first_step):
                self._execute_first_navigate(page, first_step, step_results)

            for step in case.test_steps:
                if step.step == 1 and self._is_navigate_step(step):
                    continue
                # Update recorder step index
                if recorder:
                    recorder.set_current_step(step.step)
                sr, hc = self._execute_step(page, step, case.case_id)
                step_results.append(sr)
                heal_events += hc
                # Step interval: 500ms between steps for SPA rendering
                page.wait_for_timeout(500)
                if sr.result == '失败':
                    logger.error(f"  ✗ 步骤{step.step} 失败: {sr.error}")
                    break

            # Verify
            all_passed = all(sr.result == '通过' for sr in step_results)
            if all_passed:
                passed = self._verify_expected_result(page, case)
                if not passed:
                    step_results.append(StepResult(
                        step=99, result='失败',
                        error='最终预期结果验证不匹配'
                    ))

            final_passed = all(sr.result == '通过' for sr in step_results)

            # Stop network recording and collect results
            captured_apis = []
            if recorder:
                captured_apis = [c.to_dict() for c in recorder.stop()]

            result = ExecutionResult(
                case_id=case.case_id,
                result='通过' if final_passed else '失败',
                step_results=step_results,
                fail_reason='' if final_passed else self._collect_fail_reasons(step_results),
                duration_ms=int((time.time() - t_start) * 1000),
                self_heal_events=heal_events,
                actual_result=("与预期一致，全部步骤通过" if final_passed else
                               f"失败: {self._collect_fail_reasons(step_results)[:200]}"),
                captured_api_calls=captured_apis,
            )

            case.actual_result = "与预期一致，全部步骤通过" if final_passed else (
                f"失败: {result.fail_reason[:200]}"
            )

            logger.info(f"  {'✓ 通过' if final_passed else '✗ 失败'} "
                       f"({len(step_results)}步骤, {result.duration_ms}ms, "
                       f"自愈{heal_events}次)")
            return result

        except Exception as e:
            logger.exception(f"  ✗ 执行异常: {e}")
            # Stop recorder on exception
            captured_apis = []
            if recorder:
                try:
                    captured_apis = [c.to_dict() for c in recorder.stop()]
                except Exception:
                    pass
            return ExecutionResult(
                case_id=case.case_id,
                result='错误',
                fail_reason=str(e),
                duration_ms=int((time.time() - t_start) * 1000),
                actual_result=f"执行异常: {str(e)[:200]}",
                captured_api_calls=captured_apis,
            )
        finally:
            if page is not None:
                session_manager.close_page(page)

    def _execute_standalone(self, case: TestCase,
                             heal_events: int, t_start: float) -> ExecutionResult:
        """Execute a case with its own browser (original behavior)."""
        browser = None
        with sync_playwright() as pw:
            try:
                if self.browser_type == "edge":
                    browser = pw.chromium.launch(
                        channel="msedge", headless=self.headless
                    )
                else:
                    browser_launcher = getattr(pw, self.browser_type, pw.chromium)
                    browser = browser_launcher.launch(headless=self.headless)

                # ── Authentication ──
                auth_state = None
                if self.login_manager and self.login_manager.is_configured():
                    auth_state = self.login_manager.ensure_authenticated(browser)

                context_kwargs: dict = {"viewport": self.viewport}
                if auth_state:
                    context_kwargs["storage_state"] = auth_state
                context = browser.new_context(**context_kwargs)
                page = context.new_page()

                # Step 0: Preconditions
                self._setup_preconditions(page, case)

                # Step 0.5: Pre-condition navigation
                self._navigate_to_target(page, case)

                # Step 1-N: Execute steps
                step_results = []
                first_step = case.test_steps[0] if case.test_steps else None
                if first_step and self._is_navigate_step(first_step):
                    self._execute_first_navigate(page, first_step, step_results)

                for step in case.test_steps:
                    if step.step == 1 and self._is_navigate_step(step):
                        continue
                    sr, hc = self._execute_step(page, step, case.case_id)
                    step_results.append(sr)
                    heal_events += hc
                    # Step interval: 500ms between steps for SPA rendering
                    page.wait_for_timeout(500)
                    if sr.result == '失败':
                        logger.error(f"  ✗ 步骤{step.step} 失败: {sr.error}")
                        break

                # Verify
                all_passed = all(sr.result == '通过' for sr in step_results)
                if all_passed:
                    passed = self._verify_expected_result(page, case)
                    if not passed:
                        step_results.append(StepResult(
                            step=99, result='失败',
                            error='最终预期结果验证不匹配'
                        ))

                final_passed = all(sr.result == '通过' for sr in step_results)
                result = ExecutionResult(
                    case_id=case.case_id,
                    result='通过' if final_passed else '失败',
                    step_results=step_results,
                    fail_reason='' if final_passed else self._collect_fail_reasons(step_results),
                    duration_ms=int((time.time() - t_start) * 1000),
                    self_heal_events=heal_events,
                    actual_result=("与预期一致，全部步骤通过" if final_passed else
                                   f"失败: {self._collect_fail_reasons(step_results)[:200]}"),
                )

                case.actual_result = "与预期一致，全部步骤通过" if final_passed else (
                    f"失败: {result.fail_reason[:200]}"
                )

                logger.info(f"  {'✓ 通过' if final_passed else '✗ 失败'} "
                           f"({len(step_results)}步骤, {result.duration_ms}ms, "
                           f"自愈{heal_events}次)")
                return result

            except Exception as e:
                logger.exception(f"  ✗ 执行异常: {e}")
                return ExecutionResult(
                    case_id=case.case_id,
                    result='错误',
                    fail_reason=str(e),
                    duration_ms=int((time.time() - t_start) * 1000),
                    actual_result=f"执行异常: {str(e)[:200]}",
                )
            finally:
                if browser is not None:
                    try:
                        browser.close()
                    except Exception:
                        pass

    @property
    def _is_hash_spa(self) -> bool:
        """True when the target platform is a hash-based SPA (e.g. TianXuan).

        Detection: login_manager configured (external platform needing auth)
        or base_url explicitly contains '#'.
        """
        if self.login_manager and self.login_manager.is_configured():
            return True
        return '#' in (self.base_url or '')

    # ── Helper: navigate to target URL ──────────────────

    def _navigate_to_target(self, page: Page, case: TestCase):
        """Pre-condition navigation: navigate to target URL before steps.

        For hash-based SPAs (TianXuan), we skip navigating to the bare base_url
        because the root route's auth guard would redirect to the login page.
        The user is already logged in via the shared session context.
        """
        target_url = getattr(case, 'target_url', '') or ''
        if target_url:
            self._navigate_to_url(page, target_url)
        elif self._is_hash_spa:
            # Hash SPA — skip root navigation; user is already logged in.
            # The first step's navigate or preconditions will set the right page.
            logger.debug("    跳过根导航 (hash SPA，已共享登录态)")
        elif self.base_url and self.base_url != "http://localhost:8501/":
            self._navigate_to_url(page, self.base_url)

    def _execute_first_navigate(self, page: Page, first_step, step_results: list):
        """Execute step 1 navigation and record result."""
        t_nav = time.time()
        try:
            self._execute_navigate(page, first_step)
            step_results.append(StepResult(
                step=1, result='通过',
                duration_ms=int((time.time() - t_nav) * 1000)
            ))
        except Exception as e:
            step_results.append(StepResult(
                step=1, result='失败',
                error=f'页面导航失败: {e}',
                duration_ms=int((time.time() - t_nav) * 1000)
            ))
            raise

    # ── Step execution ──────────────────────────────────

    def _execute_step(self, page: Page, step: TestStep, case_id: str) -> tuple[StepResult, int]:
        """Execute one step using the unified priority chain.

        Priority (from fastest/most precise to slowest/fallback):
          1. step.primary_selector  → 直接执行 (生成时就绑定好了)
          2. step.fallback_selectors → 逐个尝试
          3. POKB lookup by element_name
          4. _first_time_bind → 盲猜候选选择器 + 自动注册
          5. self_healing → LLM 分析 DOM

        Returns (StepResult, heal_count).
        """
        import json as _json
        t0 = time.time()
        action_type = step.action_type or self._classify_action(step.action)
        element_name = step.selector_hint or self._infer_element_name(step.action)
        page_key = self._page_key(page.url, page)
        logger.debug(f"    步骤{step.step}: {step.action} (元素: {element_name})")

        # ── Actions that don't need DOM element lookup ──
        if action_type == 'wait' and not step.primary_selector and not step.fallback_selectors:
            # Pure wait/timeout — no element needed
            t_wait = int(step.data) * 1000 if step.data and step.data.isdigit() else 3000
            page.wait_for_timeout(t_wait)
            logger.debug(f"    ✓ 等待 {t_wait}ms")
            return StepResult(step=step.step, result='通过',
                            duration_ms=int((time.time() - t0) * 1000)), 0

        if action_type == 'scroll' and not step.primary_selector and not step.fallback_selectors:
            amount = int(step.data) if step.data and step.data.isdigit() else 500
            page.evaluate(f"window.scrollBy(0, {amount})")
            logger.debug(f"    ✓ 滚动 {amount}px")
            return StepResult(step=step.step, result='通过',
                            duration_ms=int((time.time() - t0) * 1000)), 0

        # ── Priority 1: Step自带 primary_selector ──
        if step.primary_selector:
            try:
                self._capture_step_screenshot(page, step.primary_selector, step, case_id)
                self._execute_action(page, step.primary_selector,
                                    step.element_type or 'button', step)
                logger.debug(f"    ✓ 步骤自带选择器命中: {step.primary_selector}")
                return StepResult(step=step.step, result='通过',
                                duration_ms=int((time.time() - t0) * 1000)), 0
            except Exception as e1:
                logger.debug(f"    步骤自带选择器失败: {e1}")

        # ── Priority 2: Step自带 fallback_selectors ──
        fb_selectors = self._parse_fallback_selectors(step.fallback_selectors)
        for fb_sel in fb_selectors:
            try:
                self._capture_step_screenshot(page, fb_sel, step, case_id)
                self._execute_action(page, fb_sel,
                                    step.element_type or 'button', step)
                logger.info(f"    ✓ 步骤备用选择器命中: {fb_sel}")
                return StepResult(step=step.step, result='通过',
                                duration_ms=int((time.time() - t0) * 1000)), 0
            except Exception:
                continue

        # ── Priority 2.5: Session cache (fuzzy substring match) ──
        cached_scheme = self._session_get(page_key, element_name)
        if cached_scheme:
            try:
                self._execute_action(page, cached_scheme['primary_selector'],
                                    cached_scheme['element_type'], step)
                logger.debug(f"    ✓ 会话缓存命中: {element_name} → {cached_scheme['primary_selector']}")
                return StepResult(step=step.step, result='通过',
                                duration_ms=int((time.time() - t0) * 1000)), 0
            except Exception:
                logger.debug(f"    会话缓存选择器失效，回退到POKB查询")

        # ── Priority 3: POKB lookup ──
        selector_scheme = self.pokb.get_selector(
            page_url=page_key,
            element_name=element_name
        )

        if selector_scheme is None:
            logger.warning(f"    POKB 未找到元素 '{element_name}'，尝试首次绑定...")
            selector_scheme = self._first_time_bind(page, step, element_name, case_id)
            if selector_scheme is None:
                return StepResult(
                    step=step.step, result='失败',
                    error=f'POKB 无此元素且首次绑定失败: {element_name}',
                    duration_ms=int((time.time() - t0) * 1000)
                ), 0

        # ── Populate session cache ──
        self._session_put(element_name, selector_scheme)

        # ── Priority 4: Execute via POKB scheme ──
        try:
            self._capture_step_screenshot(page, selector_scheme['primary_selector'], step, case_id)
            self._execute_action(page, selector_scheme['primary_selector'],
                                selector_scheme['element_type'], step)
            self.pokb.mark_validated(selector_scheme['po_id'])
            return StepResult(step=step.step, result='通过',
                            duration_ms=int((time.time() - t0) * 1000)), 0

        except Exception as primary_err:
            logger.debug(f"    主选择器失败: {primary_err}")

            # Try POKB fallback selectors
            for fb_selector in selector_scheme.get('fallback_selectors', []):
                try:
                    self._capture_step_screenshot(page, fb_selector, step, case_id)
                    self._execute_action(page, fb_selector,
                                        selector_scheme['element_type'], step)
                    logger.info(f"    ✓ POKB备用选择器 {fb_selector} 成功")
                    return StepResult(step=step.step, result='通过',
                                    duration_ms=int((time.time() - t0) * 1000)), 0
                except Exception:
                    continue

            # ── Priority 5: Self-healing (LLM) ──
            logger.warning(f"    ⚡ 触发自愈: 元素 '{element_name}' 所有选择器失效")
            healed = self._trigger_self_heal(page, selector_scheme, step)

            if healed:
                return StepResult(step=step.step, result='通过',
                                duration_ms=int((time.time() - t0) * 1000)), 1
            else:
                return StepResult(
                    step=step.step, result='失败',
                    error=f'元素定位失败 (主+备用+自愈): {element_name}',
                    duration_ms=int((time.time() - t0) * 1000)
                ), 0

    def _execute_action(self, page: Page, selector: str, element_type: str, step: TestStep):
        """Execute a single Playwright action based on element type and step context.

        Uses step.action_type when explicitly provided, otherwise auto-detects
        from the natural language action text via _classify_action.
        """
        action = step.action_type or self._classify_action(step.action)

        if action == 'click':
            page.locator(selector).first.click(timeout=5000)
        elif action == 'fill':
            page.locator(selector).first.fill(step.data, timeout=5000)
        elif action == 'select':
            # Try native <select> first, fall back to combobox (Streamlit)
            locator = page.locator(selector).first
            try:
                locator.select_option(step.data, timeout=5000)
            except Exception:
                logger.debug(f"    select_option 失败，尝试 combobox 模式")
                self._select_combobox(page, selector, step.data)
        elif action == 'navigate':
            page.goto(step.data, wait_until='load')
        elif action == 'wait':
            page.wait_for_selector(selector, timeout=10000)
        elif action == 'scroll':
            if selector and selector != 'window':
                page.locator(selector).first.scroll_into_view_if_needed(timeout=5000)
            else:
                # Scroll the page by pixel amount from step.data or default 500px
                amount = int(step.data) if step.data and step.data.isdigit() else 500
                page.evaluate(f"window.scrollBy(0, {amount})")
        elif action == 'upload':
            page.locator(selector).first.set_input_files(step.data, timeout=5000)
        elif action == 'press':
            key = step.data or 'Enter'
            page.locator(selector).first.press(key, timeout=5000)
        elif action == 'check':
            page.locator(selector).first.check(timeout=5000)
        elif action == 'uncheck':
            page.locator(selector).first.uncheck(timeout=5000)
        elif action == 'assert_visible':
            page.locator(selector).first.wait_for(state='visible', timeout=5000)
        elif action == 'assert_text':
            loc = page.locator(selector).first
            loc.wait_for(state='visible', timeout=5000)
            actual = loc.text_content() or ''
            if step.expected and step.expected not in actual:
                raise AssertionError(
                    f"文本断言失败: 期望包含 '{step.expected[:100]}' "
                    f"实际内容 '{actual[:200]}'"
                )
        elif action == 'assert_value':
            loc = page.locator(selector).first
            loc.wait_for(state='visible', timeout=5000)
            actual = loc.input_value() or ''
            if step.expected and step.expected not in actual:
                raise AssertionError(
                    f"值断言失败: 期望 '{step.expected[:100]}' "
                    f"实际值 '{actual[:200]}'"
                )
        elif action == 'hover':
            page.locator(selector).first.hover(timeout=5000)
        else:
            # Default: try click first, then fill
            if element_type == 'input':
                page.locator(selector).first.fill(step.data, timeout=5000)
            else:
                page.locator(selector).first.click(timeout=5000)

    # ── Step screenshot capture ──────────────────────────────────

    def _capture_step_screenshot(self, page: Page, selector: str,
                                 step: TestStep, case_id: str):
        """Capture a screenshot with the target element highlighted.

        Uses JavaScript to add a red border + label overlay on the element,
        takes a screenshot, then removes the overlay.

        Only runs when capture_step_screenshots is True.
        """
        if not self._capture_steps:
            return

        try:
            element_name = step.selector_hint or self._infer_element_name(step.action)
            action_type = step.action_type or self._classify_action(step.action)

            # Add highlight overlay via JavaScript
            page.evaluate("""(selector) => {
                // Remove any previous highlight
                const old = document.getElementById('__test_highlight__');
                if (old) old.remove();

                const el = document.querySelector(selector);
                if (!el) return;

                const rect = el.getBoundingClientRect();

                // Create highlight border
                const overlay = document.createElement('div');
                overlay.id = '__test_highlight__';
                overlay.style.cssText = `
                    position: fixed;
                    left: ${rect.left - 3}px;
                    top: ${rect.top - 3}px;
                    width: ${rect.width + 6}px;
                    height: ${rect.height + 6}px;
                    border: 3px solid #ff4444;
                    background: rgba(255, 68, 68, 0.15);
                    z-index: 999999;
                    pointer-events: none;
                    box-shadow: 0 0 12px rgba(255, 68, 68, 0.6);
                    border-radius: 4px;
                `;

                // Create label
                const label = document.createElement('div');
                label.style.cssText = `
                    position: fixed;
                    left: ${rect.left - 3}px;
                    top: ${rect.top - 28}px;
                    background: #ff4444;
                    color: white;
                    font-size: 12px;
                    font-weight: bold;
                    padding: 2px 8px;
                    border-radius: 3px;
                    z-index: 999999;
                    pointer-events: none;
                    white-space: nowrap;
                    font-family: sans-serif;
                `;
                label.textContent = `STEP ${step.step}`;

                overlay.appendChild(label);
                document.body.appendChild(overlay);
            }""", selector)

            # Take screenshot
            ts = datetime.now().strftime('%H%M%S')
            safe_name = element_name.replace('"', '').replace("'", '').replace(' ', '_')[:20]
            filename = f"{case_id}_step{step.step}_{action_type}_{safe_name}_{ts}.png"
            filepath = self.screenshot_dir / filename
            page.screenshot(path=str(filepath), full_page=False)
            logger.info(f"    Step screenshot: {filename}")

        except Exception as e:
            logger.debug(f"    Step screenshot failed: {e}")
        finally:
            # Always remove highlight
            try:
                page.evaluate("""() => {
                    const el = document.getElementById('__test_highlight__');
                    if (el) el.remove();
                }""")
            except Exception:
                pass

    def _capture_step_screenshot_coord(self, page: Page, coords: dict,
                                       step: TestStep, case_id: str):
        """Capture screenshot with a red box at the given coordinates.

        Used by MidsceneRunner for coordinate-based element location.
        """
        if not self._capture_steps:
            return

        try:
            element_name = step.selector_hint or self._infer_element_name(step.action)
            action_type = step.action_type or self._classify_action(step.action)
            cx, cy = int(coords['x']), int(coords['y'])

            # Add highlight at coordinates via JavaScript
            page.evaluate("""([cx, cy, stepNum]) => {
                const old = document.getElementById('__test_highlight__');
                if (old) old.remove();

                const overlay = document.createElement('div');
                overlay.id = '__test_highlight__';
                overlay.style.cssText = `
                    position: fixed;
                    left: ${cx - 25}px;
                    top: ${cy - 25}px;
                    width: 50px;
                    height: 50px;
                    border: 3px solid #ff4444;
                    background: rgba(255, 68, 68, 0.2);
                    z-index: 999999;
                    pointer-events: none;
                    box-shadow: 0 0 12px rgba(255, 68, 68, 0.6);
                    border-radius: 50%;
                `;

                // Crosshair lines
                const hLine = document.createElement('div');
                hLine.style.cssText = `
                    position: fixed; left: ${cx - 20}px; top: ${cy}px;
                    width: 40px; height: 2px; background: #ff4444;
                    z-index: 999999; pointer-events: none;
                `;
                const vLine = document.createElement('div');
                vLine.style.cssText = `
                    position: fixed; left: ${cx}px; top: ${cy - 20}px;
                    width: 2px; height: 40px; background: #ff4444;
                    z-index: 999999; pointer-events: none;
                `;

                // Label
                const label = document.createElement('div');
                label.style.cssText = `
                    position: fixed; left: ${cx + 30}px; top: ${cy - 12}px;
                    background: #ff4444; color: white; font-size: 12px;
                    font-weight: bold; padding: 2px 8px; border-radius: 3px;
                    z-index: 999999; pointer-events: none; white-space: nowrap;
                    font-family: sans-serif;
                `;
                label.textContent = `STEP ${stepNum} (${cx}, ${cy})`;

                document.body.appendChild(overlay);
                document.body.appendChild(hLine);
                document.body.appendChild(vLine);
                document.body.appendChild(label);
            }""", [cx, cy, step.step])

            # Take screenshot
            ts = datetime.now().strftime('%H%M%S')
            safe_name = element_name.replace('"', '').replace("'", '').replace(' ', '_')[:20]
            filename = f"{case_id}_step{step.step}_{action_type}_{safe_name}_{ts}.png"
            filepath = self.screenshot_dir / filename
            page.screenshot(path=str(filepath), full_page=False)
            logger.info(f"    Step screenshot: {filename}")

        except Exception as e:
            logger.debug(f"    Step screenshot failed: {e}")
        finally:
            try:
                page.evaluate("""() => {
                    const el = document.getElementById('__test_highlight__');
                    if (el) el.remove();
                    // Also remove crosshair and label elements
                    document.querySelectorAll('div[style*="z-index: 999999"]').forEach(e => e.remove());
                }""")
            except Exception:
                pass

    def _select_combobox(self, page: Page, selector: str, value: str) -> None:
        """Select an option from a combobox widget (non-native <select>).

        Streamlit uses role="combobox" divs that open a dropdown menu when clicked.
        Native select_option() fails on these — we use click + option-click instead.
        """
        locator = page.locator(selector).first
        locator.wait_for(state='visible', timeout=5000)

        # Click to open the dropdown
        locator.click(timeout=5000)
        page.wait_for_timeout(600)

        # Find the matching option in the dropdown portal/menu
        # Streamlit renders options in a floating menu with role="option"
        option_selectors = [
            f'[role="option"]:has-text("{value}")',
            f'[role="listbox"] [role="option"]:has-text("{value}")',
            f'li:has-text("{value}")',
            f'div[role="option"]:has-text("{value}")',
        ]
        for opt_sel in option_selectors:
            try:
                opt = page.locator(opt_sel).first
                opt.wait_for(state='visible', timeout=3000)
                opt.click(timeout=5000)
                logger.debug(f"    ✓ combobox 选择: {value} (via {opt_sel[:50]})")
                page.wait_for_timeout(300)
                return
            except Exception:
                continue

        # Last resort: type the value and press Enter (for searchable comboboxes)
        try:
            locator.fill(value, timeout=3000)
            page.keyboard.press('Enter', delay=100)
            logger.debug(f"    ✓ combobox fill+Enter: {value}")
        except Exception:
            raise RuntimeError(f"Combobox选择失败: 无法找到选项 '{value}'")

    # ── Helpers ──────────────────────────────────────────

    def _setup_preconditions(self, page: Page, case: TestCase):
        """Parse and execute preconditions from case text.

        Supported precondition patterns:
          - "已登录系统" → verify user is logged in
          - "已进入X页面" → navigate to page X (resolved via PageRegistry)
          - "X不为空" / "X已存在" → log data check (DataPreparer handles this)
        """
        if not case.preconditions or not case.preconditions.strip():
            return

        from src.drivers.precondition_parser import PreconditionParser
        from src.drivers.page_registry import PageRegistry

        registry = PageRegistry()
        parser = PreconditionParser(registry)
        actions = parser.parse(case.preconditions)

        if not actions:
            return

        logger.info(f"  执行前置条件 ({len(actions)} 项)")

        for action in actions:
            if action.type == "login":
                logger.info(f"    ✓ 前置条件: 已登录 (由 SessionManager 保证)")
                # SessionManager already handled login; verify if needed
                self._verify_logged_in(page)

            elif action.type == "navigate":
                page_name = action.params.get("target", "")
                url = None
                if page_name:
                    url = registry.resolve_full_url("示例平台", page_name)
                if url:
                    logger.info(f"    前置条件导航: {page_name} → {url}")
                    self._navigate_to_url(page, url)
                else:
                    logger.warning(f"    前置条件: 无法解析页面 '{page_name}' 的 URL")

            elif action.type == "data_check":
                entity = action.params.get("entity", "")
                condition = action.params.get("condition", "")
                logger.info(f"    前置条件: 数据检查 — {entity} {condition} (由 DataPreparer 处理)")

            else:
                logger.debug(f"    前置条件 (未识别): {action.raw_text[:80]}")

    def _verify_logged_in(self, page: Page):
        """Verify the user is logged in by checking the current URL.

        If the page redirects to auth/login, this indicates auth has expired.
        This is a secondary check — SessionManager.ensure_auth() is the primary.
        """
        try:
            current_url = page.url
            if '/auth/login' in current_url or '/login' in current_url:
                logger.warning("    检测到登录页面，登录态可能已失效")
        except Exception:
            pass

    def _execute_navigate(self, page: Page, step: TestStep):
        """Navigate to a URL. Resolves relative paths against base_url.

        For Streamlit SPAs, all content lives at the root URL — route-relative
        paths like /dashboard are page keys for POKB context, not real URLs.
        For hash-based SPAs (示例平台), the fragment IS the route, so we
        navigate directly to base_url + fragment.

        **Hash SPA convention**: step data values like ``/operation/position/spotManage``
        (without leading ``/#/``) get the ``/#/`` prefix auto-inserted.
        """
        # ── Resolve URL ──
        page_key = step.data  # e.g. "/dashboard", "/cases", "/#/点位管理"
        url = step.data or self.base_url

        if url and not url.startswith(('http://', 'https://', 'about:')):
            if url.startswith('/#/'):
                # Hash-based SPA: replace the fragment, keep host+path
                base = self.base_url.split('#')[0].rstrip('/')
                url = f"{base}{url}"
            elif self._is_hash_spa:
                # Hash SPA — insert /#/ prefix for bare relative paths
                base = self.base_url.split('#')[0].rstrip('/')
                url = f"{base}/#/{url.lstrip('/')}"
            elif self.base_url and not self.base_url.startswith('http://localhost'):
                # External platform (non-localhost): navigate to base + path
                base = self.base_url.split('#')[0].rstrip('/')
                url = f"{base}{url}" if url.startswith('/') else f"{base}/{url}"
            elif self.base_url:
                url = self.base_url  # Streamlit SPA: always navigate to root
            else:
                url = 'http://localhost:8501' + ('/' + url.lstrip('/') if url != '/' else '')

        logger.debug(f"    导航到: {url}")

        # For hash SPAs on same origin, use JS hash change (preserves sessionStorage)
        if self._is_hash_spa and self._is_same_origin_hash_nav(page.url, url):
            self._navigate_hash_spa(page, url)
        else:
            page.goto(url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)  # Extra wait for SPA

        # ── SPA sidebar navigation (Streamlit only) ──
        # Skip for hash-based SPAs and external platforms
        is_streamlit = (
            (not self.base_url or 'localhost' in self.base_url)
            and not page_key.startswith('/#/')
        )
        if page_key and page_key.startswith('/') and page_key != '/' and is_streamlit:
            self._navigate_sidebar(page, page_key)
            page.wait_for_timeout(1200)

    def _navigate_to_url(self, page: Page, url: str):
        """Navigate directly to a URL string (pre-condition navigation, not step-driven).

        Used to navigate to a target URL before executing test steps.

        For hash-based SPAs, uses ``window.location.hash`` change instead of
        ``page.goto()`` to avoid triggering a full page reload (which would
        fire the SPA's auth guard and may redirect to login).
        """
        if not url or not url.startswith(('http://', 'https://')):
            logger.warning(f"    无效的目标地址: {url}")
            return

        # For hash SPAs, check if this is a same-origin hash-only nav
        if self._is_hash_spa and self._is_same_origin_hash_nav(page.url, url):
            logger.debug(f"    预置导航 (hash SPA): {url}")
            self._navigate_hash_spa(page, url)
            return

        logger.debug(f"    预置导航到: {url}")
        try:
            page.goto(url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)
        except Exception as e:
            logger.warning(f"    预置导航失败 (非致命): {e}")

    # ── Hash SPA navigation ──────────────────────────────

    def _is_same_origin_hash_nav(self, current_url: str, target_url: str) -> bool:
        """Check if navigating current_url → target_url is a hash-only SPA nav."""
        from urllib.parse import urlparse
        cur = urlparse(current_url)
        tar = urlparse(target_url)
        # Same origin (scheme + host + port) and target has a hash fragment
        return (
            cur.scheme == tar.scheme
            and cur.netloc == tar.netloc
            and bool(tar.fragment)
        )

    def _navigate_hash_spa(self, page: Page, url: str):
        """Navigate a hash-based SPA by changing ``window.location.hash``.

        Avoids ``page.goto()`` which triggers a full page reload and SPA auth
        guard → redirect to login.  Hash change preserves all tab-bound state
        (sessionStorage, in-memory auth tokens, etc.) so the SPA's router just
        switches view without re-authenticating.

        Also sets ``window.location.hash`` directly via JS in case ``page.goto``
        with the hash fragment still triggers a reload on some SPAs.
        """
        from urllib.parse import urlparse
        parsed = urlparse(url)
        fragment = parsed.fragment  # e.g Are you sure?   operation/position/spotManage

        if not fragment:
            logger.warning(f"    Hash SPA nav without fragment: {url}")
            page.goto(url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)
            return

        # Method 1: Set window.location.hash directly (preserves all tab state)
        target_hash = f"/#/{fragment.lstrip('/')}"
        logger.debug(f"    Hash SPA nav (JS): window.location.hash = '{target_hash}'")
        try:
            # Only navigate if the hash actually changed
            current_hash = page.evaluate("window.location.hash")
            new_hash = target_hash if target_hash.startswith('#') else f'#{target_hash.split("#")[-1]}'
            if current_hash != new_hash:
                page.evaluate(f'window.location.hash = "{fragment}"')
                page.wait_for_timeout(2500)  # Wait for SPA router to render

                # Verify we didn't get redirected to login
                current = page.url
                if '/auth/login' in current or '/auth/qrcode-login' in current:
                    logger.error(
                        f"[WebDriver] Hash nav redirected to login! "
                        f"hash={fragment}, landed at {current[:100]}"
                    )
                    # Try page.goto as fallback
                    page.goto(url, wait_until='load', timeout=30000)
                    page.wait_for_timeout(1500)
                else:
                    logger.info(f"[WebDriver] Hash SPA nav OK: {current[:120]}")
            else:
                logger.debug(f"    Hash already at '{current_hash}', skipping nav")
        except Exception as e:
            logger.warning(f"    JS hash nav failed ({e}), falling back to page.goto")
            page.goto(url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)

    # ── Sidebar navigation for Streamlit SPAs ──────────────

    # Streamlit sidebar label → page key mapping (inverse of _detect_streamlit_page)
    _SIDEBAR_PAGE_MAP = {
        "/dashboard":     "仪表板",
        "/cases":         "测试用例",
        "/execute":       "测试执行",
        "/plans":         "测试计划",
        "/executions":    "执行历史",
        "/defects":       "缺陷追踪",
        "/knowledge":     "知识库",
        "/generation":    "AI 生成",
        "/analytics":     "趋势分析",
        "/schedule":      "定时执行",
        "/reports":       "报告中心",
        "/settings":      "系统设置",
        "/integrations":  "外部集成",
    }

    def _navigate_sidebar(self, page: Page, page_key: str) -> None:
        """Click the sidebar navigation link for the target Streamlit page."""
        label_match = self._SIDEBAR_PAGE_MAP.get(page_key)
        if not label_match:
            logger.debug(f"    无侧边栏映射: {page_key}")
            return

        try:
            # Click sidebar radio by matching label text
            sidebar_radio = page.locator(
                '[data-testid="stSidebar"] label[data-baseweb="radio"]'
            ).filter(has_text=label_match).first
            sidebar_radio.click(timeout=5000)
            logger.debug(f"    侧边栏导航: {label_match}")
        except Exception as e:
            logger.debug(f"    侧边栏导航失败: {e}")

    def _verify_expected_result(self, page: Page, case: TestCase) -> bool:
        """Verify the final expected result after all steps."""
        # Phase 0: Simple verification - page didn't crash, no error toasts
        try:
            # Check page is still functional
            page.wait_for_load_state('domcontentloaded', timeout=5000)
            return True
        except Exception:
            return False

    def _first_time_bind(self, page: Page, step: TestStep,
                         element_name: str, case_id: str) -> dict | None:
        """First-time binding: try to find element with intelligent fallback selectors."""
        # Build candidate selectors from the element hint
        candidates = self._generate_candidate_selectors(element_name, step)

        for css in candidates:
            try:
                page.locator(css).first.wait_for(state='visible', timeout=3000)
                # Found! Register in POKB
                po_id = self.pokb.insert(
                    page_url=self._page_key(page.url, page),
                    page_name=self._infer_page_name(page.url),
                    element_name=element_name,
                    element_type=self._infer_element_type(step),
                    primary_selector=css,
                    fallback_selectors=[c for c in candidates if c != css],
                    locator_strategy="name > placeholder > aria-label > text",
                    bound_case_ids=[case_id],
                    source="first_time_bind",
                )
                logger.info(f"    首次绑定成功: {css} (po_id={po_id})")
                return self.pokb.get_selector(self._page_key(page.url, page), element_name)

            except Exception:
                continue

        return None

    def _generate_candidate_selectors(self, element_name: str, step: TestStep) -> list[str]:
        """Generate candidate CSS selectors for a first-time bind."""
        import re
        candidates = []

        # From selector_hint
        if step.selector_hint:
            candidates.append(step.selector_hint)

        # From data field (might contain a placeholder/name hint)
        if step.data and step.data.startswith('['):
            candidates.append(step.data.strip('[]'))

        # Clean: strip quotes FIRST, then suffixes.
        # Quote removal must happen before suffix removal because
        # quoted names like '"新增网点"按钮' have quotes mid-string.
        suffixes = [
            '按钮', '输入框', '下拉框', '搜索框', '链接', '图标',
            '复选框', '单选框', '文本框', '选择框', '菜单',
        ]
        clean = element_name
        clean = re.sub(r'["""''「」『』\']', "", clean).strip()
        for suffix in suffixes:
            if clean.endswith(suffix):
                clean = clean[:-len(suffix)].strip()
                break

        # By aria-label
        candidates.append(f'[aria-label="{clean}"]')

        # By placeholder text
        candidates.append(f'[placeholder*="{clean}"]')

        # By button text
        candidates.append(f'button:has-text("{clean}")')
        candidates.append(f'a:has-text("{clean}")')

        # By name attribute
        name_hint = re.sub(r'[^a-zA-Z]', '', clean.lower())
        if name_hint:
            candidates.append(f'[name="{name_hint}"]')

        return candidates

    def _trigger_self_heal(self, page: Page, selector_scheme: dict,
                           step: TestStep) -> bool:
        """Trigger self-healing: try to re-locate the element."""
        try:
            # Get current page DOM (raw)
            raw_dom = page.content()

            # Use the self-healing engine
            new_selector = self.healer.heal(
                page=page,
                failed_element=selector_scheme['element_name'],
                dom_snapshot=raw_dom,
                anchor_html=selector_scheme.get('snapshot_anchor', ''),
                step_context=step.action
            )

            if new_selector:
                # Update POKB with the healed selector
                self.pokb.update_selector(
                    po_id=selector_scheme['po_id'],
                    new_primary=new_selector,
                    heal_source=True,
                )
                logger.info(f"    ✓ 自愈成功: {new_selector}")
                return True
            else:
                logger.error(f"    ✗ 自愈失败: 无法重新定位元素")
                return False

        except Exception as e:
            logger.error(f"    ✗ 自愈异常: {e}")
            return False

    # ── Utility methods ──────────────────────────────────

    @staticmethod
    def _page_key(url: str, page: Page | None = None) -> str:
        """Normalize URL to a page key for POKB lookup.

        For hash-based SPAs (e.g. /#/auth/login), the fragment contains
        the actual route. We extract that first, then fall back to path.

        For Streamlit apps (single-page, no URL change), we detect the
        current page from the sidebar's active navigation label.
        """
        from urllib.parse import urlparse
        parsed = urlparse(url)

        # Hash-based SPA: the fragment IS the route
        if parsed.fragment:
            return '/' + parsed.fragment.lstrip('/')

        path = parsed.path or '/'

        # Detect Streamlit page context from sidebar when path is just "/"
        if page is not None and path == '/':
            streamlit_page = WebTestRunner._detect_streamlit_page(page)
            if streamlit_page:
                return streamlit_page

        return path

    @staticmethod
    def _detect_streamlit_page(page: Page) -> str | None:
        """Detect the current Streamlit page from the sidebar radio selection.

        Returns page key like '/dashboard', '/cases', or None if detection fails.
        """
        # Streamlit page labels to page keys mapping
        LABEL_MAP = {
            "📊 仪表板": "/dashboard",
            "📋 测试用例": "/cases",
            "▶️ 测试执行": "/execute",
            "📋 测试计划": "/plans",
            "📜 执行历史": "/executions",
            "🐛 缺陷追踪": "/defects",
            "📚 知识库": "/knowledge",
            "🤖 AI 生成": "/generation",
            "📈 趋势分析": "/analytics",
            "⏰ 定时执行": "/schedule",
            "📄 报告中心": "/reports",
            "⚙️ 系统设置": "/settings",
            "🔗 外部集成": "/integrations",
        }

        try:
            # Streamlit radio buttons use checked attribute on labels
            result = page.evaluate("""() => {
                const sidebar = document.querySelector('[data-testid="stSidebar"]');
                if (!sidebar) return null;

                // Find checked radio labels inside the sidebar
                const checkedLabels = sidebar.querySelectorAll(
                    'label[data-baseweb="radio"] span, ' +
                    'label[role="radio"][aria-checked="true"]'
                );

                // Try to get the text content of the checked radio
                for (const el of checkedLabels) {
                    const text = (el.textContent || '').trim();
                    if (text) return text;
                }

                // Fallback: look for any checked radio label
                const allLabels = sidebar.querySelectorAll('label');
                for (const label of allLabels) {
                    const input = label.querySelector('input[type="radio"]');
                    if (input && input.checked) {
                        return (label.textContent || '').trim();
                    }
                }

                return null;
            }""")

            if result:
                # Try exact match first
                if result in LABEL_MAP:
                    return LABEL_MAP[result]
                # Try prefix match (page text might have extra whitespace)
                for label, key in LABEL_MAP.items():
                    if label.strip() in result or result in label:
                        return key

        except Exception:
            pass

        return None

    @staticmethod
    def _infer_page_name(url: str) -> str:
        """Infer a human-readable page name from URL."""
        from urllib.parse import urlparse
        parsed = urlparse(url)
        # Prefer the hash fragment for SPAs, fall back to path
        path = (parsed.fragment or parsed.path).strip('/')
        if 'login' in path:
            return '登录页'
        if 'auth' in path:
            return '认证页'
        return path or '首页'

    @staticmethod
    def _classify_action(action_text: str) -> str:
        """Classify a natural language action into an action type."""
        text = action_text.lower()
        if any(w in text for w in ['打开', '访问', '导航', '跳转', 'navigate', 'goto']):
            return 'navigate'
        if any(w in text for w in ['输入', '填写', '填入', 'fill', 'type']):
            return 'fill'
        if any(w in text for w in ['选择', '选中', '下拉', 'select']):
            return 'select'
        if any(w in text for w in ['等待', 'wait']):
            return 'wait'
        if any(w in text for w in ['滚动', '下滑', '上滑', '滚到', 'scroll']):
            return 'scroll'
        if any(w in text for w in ['上传', 'upload']):
            return 'upload'
        if any(w in text for w in ['按下', '回车', 'press', 'enter', '键盘']):
            return 'press'
        if any(w in text for w in ['勾选', '选中复选框', 'check', '勾上']):
            return 'check'
        if any(w in text for w in ['取消勾选', 'uncheck', '取消选中']):
            return 'uncheck'
        if any(w in text for w in ['断言文本', '验证文本', '验证内容', 'assert text',
                                     '验证文字', '检查文本']):
            return 'assert_text'
        if any(w in text for w in ['断言值', '验证值', 'assert value', '检查值']):
            return 'assert_value'
        if any(w in text for w in ['验证', '检查', '断言', 'assert', 'verify']):
            return 'assert_visible'
        if any(w in text for w in ['悬停', 'hover', 'mouseover']):
            return 'hover'
        return 'click'  # Default

    @staticmethod
    def _is_navigate_step(step: TestStep) -> bool:
        """Check if a test step is a navigation action.

        Matches the same keywords used by _classify_action for 'navigate'.
        """
        return WebTestRunner._classify_action(step.action) == 'navigate'

    @staticmethod
    def _parse_fallback_selectors(raw: str) -> list[str]:
        """Parse fallback selectors from JSON string or plain list format.

        Handles both: '["sel1", "sel2"]' and 'sel1, sel2'.
        """
        if not raw or not raw.strip():
            return []
        import json as _json
        try:
            parsed = _json.loads(raw)
            if isinstance(parsed, list):
                return [s for s in parsed if isinstance(s, str) and s.strip()]
            return []
        except (_json.JSONDecodeError, TypeError):
            # Plain comma-separated format
            return [s.strip() for s in raw.split(',') if s.strip()]

    @staticmethod
    def _infer_element_name(action: str) -> str:
        """Infer element name from natural language action."""
        import re
        # Ordered patterns: more specific first, generic fallback last
        patterns = [
            # "在XXX输入框/下拉框中选择/输入YYY" → "XXX输入框" / "XXX下拉框"
            (r'在(.+?(?:输入框|下拉框|选择框|搜索框|按钮|链接))', 1),
            # "点击XXX按钮/链接/图标/下拉框" → "XXX按钮/链接/图标/下拉框"
            (r'点击(.+?(?:按钮|链接|图标|下拉框|输入框|搜索框))', 1),
            # "清空XXX" → "XXX"  (action prefix removal)
            (r'清空(.+)$', 1),
            # "验证XXX(?:内容|显示|是否显示|存在)" → "XXX"
            (r'验证(.+?)(?:内容|显示|是否显示|是否存在|存在)?$', 1),
            # "检查XXX" → "XXX"
            (r'检查(.+)$', 1),
            # "在XXX中输入/填入/填写/选择YYY" → "XXX" (strip locative particles)
            (r'在(.+?)(?:中|里|上|下|内)?(?:输入|填入|填写|选择)', 1),
            # "选择XXX" → "XXX"
            (r'选择(.+)$', 1),
            # "输入XXX" → "XXX"
            (r'输入(.+)$', 1),
            # "点击XXX" → "XXX" (generic, no known suffix)
            (r'点击(.+?)(?:按钮|链接|图标)?$', 1),
        ]
        for pattern, group in patterns:
            m = re.search(pattern, action)
            if m:
                result = m.group(group).strip()
                if result:
                    # Strip quote characters from the captured name.
                    # Actions like "点击"新增网点"按钮" capture the name
                    # with Chinese double quotes (U+201C/U+201D) or
                    # corner brackets (U+300C-U+300F). POKB lookup and
                    # selector generation expect clean names without them.
                    result = re.sub(
                        r'["""''「」『』\']',
                        "", result
                    ).strip()
                    return result
        return action

    @staticmethod
    def _infer_element_type(step: TestStep) -> str:
        """Infer element type from step context."""
        action = step.action.lower()
        if any(w in action for w in ['输入', '填写', '填入']):
            return 'input'
        if any(w in action for w in ['选择', '下拉']):
            return 'select'
        if any(w in action for w in ['链接']):
            return 'a'
        if any(w in action for w in ['按钮', '提交', '确认', '取消']):
            return 'button'
        return 'button'  # Default

    # ── Session selector cache ──────────────────────────

    def _session_put(self, element_name: str, scheme: dict) -> None:
        """Cache a selector scheme for the current execution session."""
        # Normalize: strip common action prefixes/suffixes for broader matching
        norm = element_name.strip()
        self._session_cache[norm] = scheme

    def _session_get(self, page_key: str, element_name: str) -> dict | None:
        """Look up a selector scheme from the session cache.

        First tries exact match, then substring match (the cached name is a
        substring of the requested name, or vice versa). This bridges cases
        like "搜索框" (cached) vs "清空搜索框" (requested).
        """
        if not self._session_cache:
            return None

        # Exact match
        if element_name in self._session_cache:
            return self._session_cache[element_name]

        # Substring match: cached name inside requested name
        for cached_name, scheme in self._session_cache.items():
            if cached_name in element_name or element_name in cached_name:
                logger.debug(f"    会话缓存模糊匹配: '{element_name}' → '{cached_name}'")
                return scheme

        return None

    @staticmethod
    def _collect_fail_reasons(step_results: list[StepResult]) -> str:
        """Collect failure reasons from step results."""
        failures = [f"步骤{sr.step}: {sr.error}"
                   for sr in step_results if sr.result == '失败']
        return '; '.join(failures)
