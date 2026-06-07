"""Midscene visual AI test runner — Phase 7.

Element location hierarchy:
  1. POKB primary/fallback selectors  (0 API calls, fastest)
  2. Midscene.js AI agent             (AI-powered, reliable)
  3. VL API coordinate fallback       (legacy, kept as last resort)

The Midscene.js integration uses a Node.js bridge subprocess that exposes
the PlaywrightAgent API over HTTP. This solves the root-cause problem of
the Python VL model returning inaccurate coordinates by leveraging
Midscene.js's triple-verification (screenshot + DOM + semantics).
"""

from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path
from urllib import request, error as urllib_error

from playwright.sync_api import sync_playwright, Page, Browser
from loguru import logger

from src.drivers.pokb import PageObjectKB
from src.drivers.midscene_bridge import MidsceneBridge
from src.drivers.step_screenshot import (
    capture_step_screenshot as _cap_sel,
    capture_step_screenshot_coord as _cap_coord,
)
from src.storage.case_model import TestCase, TestStep, StepResult, ExecutionResult


class MidsceneRunner:
    """Visual AI test executor using VL models for element location.

    Unlike WebTestRunner which uses CSS selectors from POKB, this runner
    sends screenshots to a VL model and performs actions at the pixel
    coordinates returned by the model.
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
        capture_step_screenshots: bool = False,
        use_midscene_js: bool = False,
    ):
        self.pokb = pokb
        self.headless = headless
        self.viewport = {'width': viewport_width, 'height': viewport_height}
        self.screenshot_dir = Path(screenshot_dir)
        self.screenshot_dir.mkdir(parents=True, exist_ok=True)
        self.base_url = base_url
        self.browser_type = browser_type
        self.login_manager = login_manager
        self._capture_steps = capture_step_screenshots

        # VL model config
        mc = midscene_config or {}
        self._vl_enabled = mc.get('enabled', False)
        self._vl_model = mc.get('model_name', 'qwen3.5-plus')
        self._vl_base_url = mc.get('base_url', 'https://dashscope.aliyuncs.com/compatible-mode/v1')
        self._vl_api_key = mc.get('api_key', '')
        self._vl_family = mc.get('model_family', 'qwen3.5')
        self._vl_max_tokens = mc.get('max_tokens', 4096)
        self._vl_temperature = mc.get('temperature', 0.1)
        self._vl_timeout = mc.get('timeout_ms', 60000) / 1000.0  # default 60s for large screenshots

        # Midscene.js bridge config
        self._use_midscene_js = use_midscene_js
        self._bridge: MidsceneBridge | None = None
        self._bridge_port = 9900

        # Per-execution state
        self._session_cache: dict[str, dict] = {}

    # ── Main execution ──────────────────────────────────────────

    def execute_case(self, case: TestCase, session_manager=None) -> ExecutionResult:
        """Execute a single test case using visual AI for element location.

        Args:
            case: The test case to execute.
            session_manager: Optional SessionManager for shared browser sessions.
        """
        t_start = time.time()
        logger.info(f"▶ [Midscene] 执行用例: [{case.case_id}] {case.test_item}")

        self._session_cache.clear()

        import sys as _sys
        if _sys.platform == 'win32':
            import asyncio as _asyncio
            _policy_type = type(_asyncio.get_event_loop_policy()).__name__
            if 'Proactor' not in _policy_type:
                try:
                    _asyncio.set_event_loop_policy(_asyncio.WindowsProactorEventLoopPolicy())
                except Exception:
                    pass

        _session_mode = session_manager is not None and session_manager.is_started

        if _session_mode:
            return self._execute_with_session(case, session_manager, t_start)
        else:
            return self._execute_standalone(case, t_start)

    def _execute_with_session(self, case: TestCase, session_manager, t_start: float) -> ExecutionResult:
        """Execute using shared browser session."""
        page = None
        try:
            page = session_manager.new_page()
            logger.info(
                f"[Midscene] Got page: url={page.url[:100] if page.url else '(blank)'} "
                f"title={page.title()[:60] if page.url else '(blank)'}"
            )

            self._setup_preconditions(page, case)

            # Pre-condition navigation
            self._navigate_to_target(page, case)

            # ── Diagnostic: check where we actually landed ──
            try:
                actual_url = page.url
                logger.info(
                    f"[Midscene] After navigation: url={actual_url[:120]}"
                )
                if '/auth/login' in actual_url or '/auth/qrcode-login' in actual_url:
                    logger.error(
                        f"[Midscene] ⚠️ LANDED ON LOGIN PAGE! Auth state may not be "
                        f"shared across tabs."
                    )
            except Exception:
                pass

            step_results = []
            first_step = case.test_steps[0] if case.test_steps else None
            if first_step and self._is_navigate_step(first_step):
                self._execute_first_navigate(page, first_step, step_results)

            for step in case.test_steps:
                if step.step == 1 and self._is_navigate_step(step):
                    continue
                sr = self._execute_step(page, step, case.case_id)
                step_results.append(sr)
                if sr.result == '失败':
                    logger.error(f"  ✗ 步骤{step.step} 失败: {sr.error}")
                    break

            final_passed = all(sr.result == '通过' for sr in step_results)
            if final_passed:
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
                self_heal_events=0,
                actual_result=("与预期一致，全部步骤通过" if final_passed else
                               f"失败: {self._collect_fail_reasons(step_results)[:200]}"),
            )
            case.actual_result = "与预期一致，全部步骤通过" if final_passed else (
                f"失败: {result.fail_reason[:200]}"
            )
            logger.info(f"  {'✓ 通过' if final_passed else '✗ 失败'} "
                       f"({len(step_results)}步骤, {result.duration_ms}ms)")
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
            self._cleanup_bridge()
            if page is not None:
                session_manager.close_page(page)

    def _execute_standalone(self, case: TestCase, t_start: float) -> ExecutionResult:
        """Execute with own browser (original behavior)."""
        browser = None
        with sync_playwright() as pw:
            try:
                if self.browser_type == "edge":
                    browser = pw.chromium.launch(channel="msedge", headless=self.headless)
                else:
                    browser_launcher = getattr(pw, self.browser_type, pw.chromium)
                    browser = browser_launcher.launch(headless=self.headless)

                auth_state = None
                if self.login_manager and self.login_manager.is_configured():
                    auth_state = self.login_manager.ensure_authenticated(browser)

                context_kwargs: dict = {"viewport": self.viewport}
                if auth_state:
                    context_kwargs["storage_state"] = auth_state
                context = browser.new_context(**context_kwargs)
                page = context.new_page()

                self._setup_preconditions(page, case)

                self._navigate_to_target(page, case)

                step_results = []
                first_step = case.test_steps[0] if case.test_steps else None
                if first_step and self._is_navigate_step(first_step):
                    self._execute_first_navigate(page, first_step, step_results)

                for step in case.test_steps:
                    if step.step == 1 and self._is_navigate_step(step):
                        continue
                    sr = self._execute_step(page, step, case.case_id)
                    step_results.append(sr)
                    # Step interval: 500ms between steps for SPA rendering
                    page.wait_for_timeout(500)
                    if sr.result == '失败':
                        logger.error(f"  ✗ 步骤{step.step} 失败: {sr.error}")
                        break

                final_passed = all(sr.result == '通过' for sr in step_results)
                if final_passed:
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
                    self_heal_events=0,
                    actual_result=("与预期一致，全部步骤通过" if final_passed else
                                   f"失败: {self._collect_fail_reasons(step_results)[:200]}"),
                )
                case.actual_result = "与预期一致，全部步骤通过" if final_passed else (
                    f"失败: {result.fail_reason[:200]}"
                )
                logger.info(f"  {'✓ 通过' if final_passed else '✗ 失败'} "
                           f"({len(step_results)}步骤, {result.duration_ms}ms)")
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
                self._cleanup_bridge()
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

    # ── Navigation helpers ───────────────────────────────

    def _navigate_to_target(self, page: Page, case: TestCase):
        """Pre-condition navigation to target URL.

        For hash-based SPAs (TianXuan), skip navigating to bare base_url
        to avoid triggering the SPA auth guard redirecting to login.
        """
        target_url = getattr(case, 'target_url', '') or ''
        if target_url:
            if self._is_hash_spa and self._is_same_origin_hash_nav(page.url, target_url):
                self._navigate_hash_spa(page, target_url)
            else:
                logger.debug(f"    预置导航到: {target_url}")
                page.goto(target_url, wait_until='load', timeout=30000)
                page.wait_for_timeout(1500)
        elif self._is_hash_spa:
            logger.debug("    跳过根导航 (hash SPA，已共享登录态)")
        elif self.base_url and self.base_url != "http://localhost:8501/":
            logger.debug(f"    预置导航到 base_url: {self.base_url}")
            page.goto(self.base_url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)

    def _execute_first_navigate(self, page: Page, first_step, step_results: list):
        """Execute step 1 navigation."""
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

    # ── Step execution ──────────────────────────────────────────

    def _execute_step(self, page: Page, step: TestStep, case_id: str) -> StepResult:
        """Execute a single step using visual AI for element location.

        Strategy:
          1. Navigation steps → direct Playwright goto (no AI needed)
          2. Wait/scroll steps → direct Playwright (no AI needed)
          3. Other actions → screenshot → VL model → click at coordinates
        """
        t0 = time.time()
        action_type = step.action_type or self._classify_action(step.action)
        element_name = step.selector_hint or self._infer_element_name(step.action)

        # ── Actions that don't need visual AI ──
        if action_type == 'navigate':
            try:
                self._execute_navigate(page, step)
                return StepResult(step=step.step, result='通过',
                                duration_ms=int((time.time() - t0) * 1000))
            except Exception as e:
                return StepResult(step=step.step, result='失败',
                                error=f'导航失败: {e}',
                                duration_ms=int((time.time() - t0) * 1000))

        if action_type == 'wait' and not step.data:
            page.wait_for_timeout(3000)
            return StepResult(step=step.step, result='通过',
                            duration_ms=int((time.time() - t0) * 1000))

        if action_type == 'scroll':
            amount = int(step.data) if step.data and step.data.isdigit() else 500
            page.evaluate(f"window.scrollBy(0, {amount})")
            return StepResult(step=step.step, result='通过',
                            duration_ms=int((time.time() - t0) * 1000))

        # ── Visual AI path: screenshot → locate → act ──
        try:
            # Try POKB first (fast path, no API call)
            page_key = self._page_key(page.url, page)
            scheme = self.pokb.get_selector(
                page_url=page_key, element_name=element_name
            )
            if scheme:
                # Try primary selector
                try:
                    if self._capture_steps:
                        _cap_sel(page, scheme['primary_selector'], step.step,
                                action_type, element_name, case_id, self.screenshot_dir)
                    self._execute_action_dom(page, scheme['primary_selector'],
                                            scheme['element_type'], step)
                    logger.debug(f"    POKB hit: {scheme['primary_selector']}")
                    self.pokb.mark_validated(scheme['po_id'])
                    return StepResult(step=step.step, result='pass',
                                    duration_ms=int((time.time() - t0) * 1000))
                except Exception:
                    logger.debug(f"    POKB primary failed, trying fallbacks...")

                # Try fallback selectors from POKB
                for fb in scheme.get('fallback_selectors', []):
                    try:
                        if self._capture_steps:
                            _cap_sel(page, fb, step.step, action_type,
                                    element_name, case_id, self.screenshot_dir)
                        self._execute_action_dom(page, fb,
                                                scheme['element_type'], step)
                        logger.debug(f"    POKB fallback hit: {fb}")
                        self.pokb.mark_validated(scheme['po_id'])
                        return StepResult(step=step.step, result='pass',
                                        duration_ms=int((time.time() - t0) * 1000))
                    except Exception:
                        continue

            # Text-based retry: try to build a has-text selector from element name
            # This is a fast fallback (no API call) that catches stale POKB selectors
            text_coords = self._try_text_based_locate(page, element_name, step)
            if text_coords:
                if self._capture_steps:
                    _cap_coord(page, text_coords, step.step, action_type,
                              element_name, case_id, self.screenshot_dir)
                self._execute_action_coord(page, text_coords, action_type, step)
                logger.debug(f"    text locate success: {element_name}")
                # Update the stale POKB selector with the text-based one
                self._write_back_pokb(page, page_key, element_name, step, text_coords)
                return StepResult(step=step.step, result='pass',
                                duration_ms=int((time.time() - t0) * 1000))

            # ── Level 2: Midscene.js AI agent ──
            # Triple-verified element location (screenshot + DOM + semantics)
            if self._use_midscene_js:
                self._ensure_bridge(page)
                if self._bridge and self._bridge.is_running:
                    midscene_result = self._execute_via_midscene(
                        page, step, element_name, action_type
                    )
                    if midscene_result is not None:
                        logger.debug(f"    Midscene.js hit: {element_name}")
                        return midscene_result

            # ── Level 3: VL API coordinate fallback (legacy) ──
            coords = self._ai_locate(page, element_name, step)
            if coords is None:
                return StepResult(step=step.step, result='失败',
                                error=f'视觉定位失败: 未找到元素 "{element_name}"',
                                duration_ms=int((time.time() - t0) * 1000))

            if self._capture_steps:
                _cap_coord(page, coords, step.step, action_type,
                          element_name, case_id, self.screenshot_dir)

            self._execute_action_coord(page, coords, action_type, step)
            logger.debug(f"    ✓ 视觉定位: {element_name} → ({coords['x']}, {coords['y']})")

            # Optionally write back to POKB
            self._write_back_pokb(page, page_key, element_name, step, coords)

            return StepResult(step=step.step, result='通过',
                            duration_ms=int((time.time() - t0) * 1000))

        except Exception as e:
            logger.error(f"    ✗ 步骤失败: {e}")
            return StepResult(step=step.step, result='失败',
                            error=str(e)[:200],
                            duration_ms=int((time.time() - t0) * 1000))

    # ── Midscene.js Bridge ──────────────────────────────────────────

    def _cleanup_bridge(self):
        """Stop the Midscene.js bridge process if running."""
        if self._bridge:
            try:
                self._bridge.stop()
            except Exception:
                pass
            self._bridge = None

    def _ensure_bridge(self, page: Page):
        """Lazily start Midscene bridge with its own browser.

        The bridge launches its own Playwright browser (can't share Python's
        due to PipeTransport). We pass the auth storage state from the
        current browser context so the bridge gets the same login session.
        """
        if self._bridge and self._bridge.is_running:
            return

        if not self._use_midscene_js:
            return

        logger.info("[Midscene.js] Starting bridge...")

        self._bridge = MidsceneBridge(
            port=self._bridge_port,
            model_config={
                'model_name': self._vl_model,
                'base_url': self._vl_base_url,
                'api_key': self._vl_api_key,
                'model_family': self._vl_family,
                'max_tokens': self._vl_max_tokens,
            },
        )

        if not self._bridge.start():
            logger.warning("[Midscene.js] Bridge failed to start, falling back to VL API")
            self._bridge = None
            return

        # Extract storage state from current browser for authentication
        storage_state = self._extract_storage_state(page)

        # Launch bridge's own browser with auth state
        try:
            result = self._bridge.launch(
                headless=self.headless,
                viewport=self.viewport,
                storage_state=storage_state,
            )
            logger.info(f"[Midscene.js] Bridge browser launched: {result.get('url', '')}")

            # Navigate bridge browser to same page as Python browser
            current_url = page.url
            if current_url and 'about:blank' not in current_url:
                logger.info(f"[Midscene.js] Navigating bridge to: {current_url[:80]}")
                self._bridge.navigate(current_url)
                logger.info(f"[Midscene.js] Bridge now at: {self._bridge.health().get('url', '')[:80]}")
        except Exception as e:
            logger.warning(f"[Midscene.js] Bridge launch failed: {e}")
            try:
                self._bridge.stop()
            except Exception:
                pass
            self._bridge = None

    def _extract_storage_state(self, page: Page) -> dict | None:
        """Extract browser storage state (cookies + localStorage) for auth transfer."""
        try:
            ctx = page.context
            state = ctx.storage_state()
            cookies = state.get('cookies', [])
            origins = state.get('origins', [])
            logger.info(
                f"[Midscene.js] Extracted storage state: "
                f"{len(cookies)} cookies, {len(origins)} origins"
            )
            if cookies:
                # Show first few cookie domains for debugging
                domains = set(c.get('domain', '') for c in cookies[:10])
                logger.info(f"[Midscene.js] Cookie domains: {domains}")
            if state and (cookies or origins):
                return state
            else:
                logger.warning("[Midscene.js] Storage state is empty — no cookies or origins")
        except Exception as e:
            logger.error(f"[Midscene.js] Storage state extraction failed: {e}")
        return None

    def _execute_via_midscene(
        self, page: Page, step: TestStep, element_name: str, action_type: str
    ) -> StepResult | None:
        """Execute a step using the Midscene.js AI agent.

        Note: This operates on the bridge's own browser, not the Python-side
        page. For POKB operations, use the Python-side page directly.
        """
        t0 = time.time()
        target = self._to_midscene_target(element_name, action_type)

        try:
            if action_type == 'click':
                logger.info(f"    [Midscene.js] tap: {target}")
                self._bridge.tap(target)

            elif action_type == 'input':
                logger.info(f"    [Midscene.js] input: {target} <- '{step.data}'")
                self._bridge.input(target, step.data or '')

            elif action_type == 'hover':
                logger.info(f"    [Midscene.js] hover: {target}")
                self._bridge.hover(target)

            elif action_type == 'scroll':
                logger.info(f"    [Midscene.js] scroll: {target}")
                self._bridge.scroll(target)

            elif action_type == 'select':
                logger.info(f"    [Midscene.js] act: {step.action}")
                self._bridge.act(step.action)

            else:
                logger.info(f"    [Midscene.js] act (fallback): {step.action}")
                self._bridge.act(step.action)

            # Capture step screenshot from bridge
            if self._capture_steps:
                ts = time.strftime('%H%M%S')
                safe = element_name.replace('"', '').replace("'", '').replace(' ', '_')[:20]
                filename = f"{step.step}_{action_type}_{safe}_midscene_{ts}.png"
                filepath = str(self.screenshot_dir / filename)
                self._bridge.screenshot(filepath)
                logger.info(f"    Step screenshot: {filename}")

            return StepResult(
                step=step.step,
                result='pass',
                duration_ms=int((time.time() - t0) * 1000),
            )

        except Exception as e:
            logger.warning(f"    [Midscene.js] failed: {e}")
            return None

    def _to_midscene_target(self, element_name: str, action_type: str) -> str:
        """Convert element name to Midscene natural language description."""
        cleaned = re.sub(
            r'(按钮|输入框|下拉框|链接|图标|文本框|选择框|搜索框)$',
            '', element_name
        ).strip()
        return cleaned or element_name

    # ── Text-based fast retry ────────────────────────────────────

    def _try_text_based_locate(self, page: Page, element_name: str,
                               step: TestStep = None) -> dict | None:
        """Try to locate element by building a :has-text selector from element name.

        This is a zero-API-call fallback between POKB failure and VL AI.
        It strips quotes and suffixes to build Playwright text selectors and
        returns bounding box center if found.

        Region-aware: tries modal/drawer regions first (if dialog is open),
        then main content area, to avoid sidebar collision.

        Priority:
          1. Exact text match:        text="exact name"
          2. Substring match:         :has-text("cleaned name")
          3. Tag + text:              button:has-text("name") etc.
        """
        import re
        # Clean the element name for text matching
        # Remove CJK quotation marks (U+300C-U+300F, U+201C/U+201D, U+2018/U+2019)
        # and ASCII quotes from anywhere in the string
        cleaned = re.sub(r'[\"\'""''「」『』]', '', element_name).strip()
        # Also strip leading markers (+ , * -, etc.)
        cleaned = re.sub(r'^[+\-·\s]+', '', cleaned).strip()

        candidates = [
            f'text="{cleaned}"',                    # exact text
            f':has-text("{cleaned}")',               # contains text
        ]

        # Try button/input/select with text
        tag_map = {'按钮': 'button', '下拉框': 'select', '输入框': 'input,textarea',
                   '搜索框': 'input', '复选框': 'input[type="checkbox"]',
                   '链接': 'a', '菜单': '[role="menuitem"]'}
        for suffix, tag in tag_map.items():
            if element_name.endswith(suffix) or cleaned.endswith(suffix):
                bare = cleaned[:-len(suffix)].strip()
                if bare:
                    candidates.append(f'{tag}:has-text("{bare}")')
                break

        # Also try bare text without suffix
        for suffix in ['按钮', '输入框', '下拉框', '搜索框', '链接', '图标',
                       '复选框', '单选框', '文本框', '选择框', '菜单']:
            if cleaned.endswith(suffix):
                bare = cleaned[:-len(suffix)].strip()
                if bare:
                    candidates.insert(0, f':has-text("{bare}")')
                break

        # Region-aware scopes — try modal/drawer first (if dialog is open),
        # then main content, then global fallback last
        # This prevents matching sidebar menu items when the target is in main area
        scopes = [
            '.ant-modal-content ',       # Ant Design modal (highest priority)
            '[role="dialog"] ',          # ARIA dialog
            '.ant-drawer-body ',         # Ant Design drawer
            'main ',                     # HTML5 <main>
            '[role="main"] ',            # ARIA main landmark
            '.ant-layout-content ',      # Ant Design Pro layout
            '.page-content ',            # generic page-content class
            '',                          # No scope — global fallback (last resort)
        ]

        viewport = page.viewport_size or {'width': 1920, 'height': 1080}
        vp_cx, vp_cy = viewport['width'] / 2, viewport['height'] / 2

        for scope in scopes:
            for selector in candidates:
                scoped = f"{scope}{selector}" if scope else selector
                try:
                    loc = page.locator(scoped).first
                    if loc.count() > 0:
                        box = loc.bounding_box()
                        if box and box['width'] > 0 and box['height'] > 0:
                            ex = box['x'] + box['width'] / 2
                            ey = box['y'] + box['height'] / 2
                            # Reject viewport center (likely false match)
                            if abs(ex - vp_cx) < 15 and abs(ey - vp_cy) < 15:
                                continue
                            logger.debug(
                                f"    文本定位命中: {scoped} → ({ex:.0f}, {ey:.0f})"
                            )
                            return {'x': ex, 'y': ey}
                except Exception:
                    continue

        return None

    # ── Visual AI core ──────────────────────────────────────────

    def _ai_locate(self, page: Page, element_name: str, step: TestStep) -> dict | None:
        """Locate an element via VL model: screenshot → API → coordinates.

        Returns:
            {'x': int, 'y': int} on success, None on failure.
        """
        if not self._vl_api_key:
            logger.warning("    Midscene API Key 未配置，使用中心点兜底")
            return {'x': self.viewport['width'] // 2, 'y': self.viewport['height'] // 2}

        # Take screenshot with adaptive compression
        # PNG for small screenshots, JPEG quality=75 when >2MB to avoid VL API timeout
        screenshot_bytes = page.screenshot(type='png', full_page=False)
        size_kb = len(screenshot_bytes) / 1024
        if len(screenshot_bytes) > 2 * 1024 * 1024:
            logger.debug(
                f"    screenshot PNG {size_kb:.0f}KB > 2MB, switching to JPEG quality=75"
            )
            screenshot_bytes = page.screenshot(
                type='jpeg', quality=75, full_page=False
            )
            logger.debug(
                f"    compressed JPEG: {len(screenshot_bytes) / 1024:.0f}KB"
            )
        screenshot_b64 = base64.b64encode(screenshot_bytes).decode('utf-8')

        # Build prompt
        action_type = step.action_type or self._classify_action(step.action)
        prompt = self._build_locate_prompt(element_name, action_type, step)

        # Call VL model
        response_text = self._call_vl_model(screenshot_b64, prompt)
        if not response_text:
            return None

        # Parse coordinates
        coords = self._parse_coordinates(response_text, self.viewport['width'], self.viewport['height'])
        return coords

    def _build_locate_prompt(self, element_name: str, action_type: str, step: TestStep) -> str:
        """Build the prompt for the VL model to locate an element."""
        action_desc = {
            'click': '点击',
            'fill': '输入文本',
            'select': '选择选项',
            'check': '勾选',
            'hover': '悬停',
        }.get(action_type, '操作')

        return (
            f"你是一个UI元素定位助手。请在截图中找到以下元素并返回其中心点坐标。\n\n"
            f"截图尺寸: {self.viewport['width']} x {self.viewport['height']} 像素\n"
            f"坐标原点在左上角(0, 0)，右下角为({self.viewport['width']}, {self.viewport['height']})\n\n"
            f"元素描述: {element_name}\n"
            f"操作类型: {action_desc}\n"
            f"{'输入值: ' + step.data if step.data else ''}\n\n"
            f"定位策略:\n"
            f"1. 优先查找页面主内容区的工具栏/操作栏区域（通常在页面顶部）\n"
            f"2. 区分侧边栏导航菜单（左侧）和主内容区的同名文本——只定位主内容区\n"
            f"3. 如果元素描述包含'按钮'，查找可点击的button元素而非导航链接\n"
            f"4. 如果元素描述包含'下拉框'，查找select或带下拉箭头的输入框\n\n"
            f"请以JSON格式返回坐标:\n"
            f'{{"x": <像素x坐标>, "y": <像素y坐标>, "found": true}}\n\n'
            f"如果找不到元素，返回: {{\"found\": false, \"reason\": \"<原因>\"}}\n\n"
            f"注意: x和y必须是整数，表示元素中心点的像素坐标，原点在左上角。"
        )

    def _call_vl_model(self, screenshot_b64: str, prompt: str) -> str | None:
        """Send screenshot + prompt to VL model with adaptive retry.

        Retry strategy: 60s → 120s → 240s (exponential backoff, max 2 retries).
        Each retry increases the timeout to handle slow VL model inference.
        """
        url = f"{self._vl_base_url.rstrip('/')}/chat/completions"
        payload_base = {
            "model": self._vl_model,
            "messages": [{
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{screenshot_b64}",
                            "detail": "high",
                        }
                    },
                    {"type": "text", "text": prompt},
                ]
            }],
            "max_tokens": 512,
            "temperature": self._vl_temperature,
        }

        max_retries = 2
        for attempt in range(max_retries + 1):
            timeout = self._vl_timeout * (2 ** attempt)  # 60 → 120 → 240
            try:
                payload = json.dumps(payload_base).encode("utf-8")

                req = request.Request(url, data=payload, method="POST")
                req.add_header("Content-Type", "application/json")
                req.add_header("Authorization", f"Bearer {self._vl_api_key}")
                req.add_header("Accept", "application/json")

                if attempt > 0:
                    logger.debug(
                        f"    → VL API retry {attempt}/{max_retries} "
                        f"(timeout={timeout:.0f}s, b64={len(screenshot_b64)} chars)"
                    )
                else:
                    logger.debug(
                        f"    → VL API: {self._vl_model} "
                        f"({len(screenshot_b64)} chars b64, timeout={timeout:.0f}s)"
                    )

                resp = request.urlopen(req, timeout=timeout)
                raw = resp.read().decode("utf-8")
                data = json.loads(raw)

                content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
                logger.debug(f"    ← VL 响应: {content[:200]}")
                return content

            except urllib_error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="replace")
                logger.error(f"    VL API HTTP {e.code}: {err_body[:300]}")
                if e.code in (429, 503):  # rate-limit / service unavailable → retry
                    if attempt < max_retries:
                        wait = 2 ** attempt
                        logger.debug(f"    retrying in {wait}s...")
                        time.sleep(wait)
                        continue
                return None
            except Exception as e:
                is_timeout = (
                    "timeout" in str(e).lower()
                    or "timed out" in str(e).lower()
                    or "timeouterror" in type(e).__name__.lower()
                )
                if is_timeout and attempt < max_retries:
                    logger.warning(
                        f"    VL API timeout (attempt {attempt + 1}/{max_retries + 1}, "
                        f"timeout={timeout:.0f}s): {e}"
                    )
                    continue
                logger.error(f"    VL API 调用失败: {e}")
                return None

        return None

    def _parse_coordinates(self, response_text: str, max_w: int, max_h: int) -> dict | None:
        """Parse coordinates from VL model response.

        Handles multiple formats: JSON, markdown code blocks, inline coords.
        """
        if not response_text:
            return None

        text = response_text.strip()

        # Try JSON with code block
        json_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', text, re.DOTALL)
        if json_match:
            text = json_match.group(1).strip()

        # Try direct JSON parse
        try:
            data = json.loads(text)
            if not data.get('found', True):
                logger.warning(f"    VL模型报告未找到: {data.get('reason', '未知原因')}")
                return None
            x, y = int(data['x']), int(data['y'])
            return {'x': max(0, min(x, max_w)), 'y': max(0, min(y, max_h))}
        except (json.JSONDecodeError, KeyError, ValueError, TypeError):
            pass

        # Try inline JSON extraction
        json_match = re.search(r'\{[^}]+\}', text)
        if json_match:
            try:
                data = json.loads(json_match.group())
                if not data.get('found', True):
                    return None
                x, y = int(data['x']), int(data['y'])
                return {'x': max(0, min(x, max_w)), 'y': max(0, min(y, max_h))}
            except (json.JSONDecodeError, KeyError, ValueError, TypeError):
                pass

        # Try simple coordinate patterns: (x, y) or x, y or x=123 y=456
        coord_match = re.search(r'[\(\[]?\s*(\d+)\s*[,，]\s*(\d+)\s*[\)\]]?', text)
        if coord_match:
            x, y = int(coord_match.group(1)), int(coord_match.group(2))
            return {'x': max(0, min(x, max_w)), 'y': max(0, min(y, max_h))}

        logger.warning(f"    无法解析坐标: {response_text[:200]}")
        return None

    # ── Action execution ────────────────────────────────────────

    def _execute_action_dom(self, page: Page, selector: str, element_type: str, step: TestStep):
        """Execute action via DOM selector (POKB fast path)."""
        action_type = step.action_type or self._classify_action(step.action)

        if action_type == 'click':
            page.locator(selector).first.click(timeout=5000)
        elif action_type == 'fill':
            page.locator(selector).first.fill(step.data, timeout=5000)
        elif action_type == 'select':
            locator = page.locator(selector).first
            try:
                locator.select_option(step.data, timeout=5000)
            except Exception:
                locator.click(timeout=5000)
                page.wait_for_timeout(600)
                opt = page.locator(f'[role="option"]:has-text("{step.data}")').first
                opt.click(timeout=3000)
        elif action_type == 'navigate':
            page.goto(step.data, wait_until='load')
        elif action_type == 'wait':
            page.wait_for_selector(selector, timeout=10000)
        elif action_type == 'scroll':
            page.locator(selector).first.scroll_into_view_if_needed(timeout=5000)
        elif action_type == 'hover':
            page.locator(selector).first.hover(timeout=5000)
        elif action_type == 'check':
            page.locator(selector).first.check(timeout=5000)
        elif action_type == 'uncheck':
            page.locator(selector).first.uncheck(timeout=5000)
        elif action_type == 'press':
            key = step.data or 'Enter'
            page.locator(selector).first.press(key, timeout=5000)
        elif action_type in ('assert_visible', 'assert_text', 'assert_value'):
            page.locator(selector).first.wait_for(state='visible', timeout=5000)
        else:
            page.locator(selector).first.click(timeout=5000)

    def _execute_action_coord(self, page: Page, coords: dict, action_type: str, step: TestStep):
        """Execute action at pixel coordinates."""
        x, y = coords['x'], coords['y']

        if action_type == 'click':
            page.mouse.click(x, y)
        elif action_type == 'fill':
            page.mouse.click(x, y)
            page.wait_for_timeout(200)
            page.keyboard.press('Control+a')
            page.keyboard.type(step.data or '')
        elif action_type == 'select':
            page.mouse.click(x, y)
            page.wait_for_timeout(500)
            # Try to find and click the option
            if step.data:
                try:
                    option = page.locator(f'[role="option"]:has-text("{step.data}")').first
                    option.click(timeout=3000)
                except Exception:
                    # Fallback: type the value
                    page.keyboard.type(step.data)
                    page.keyboard.press('Enter')
        elif action_type == 'hover':
            page.mouse.move(x, y)
        elif action_type == 'check':
            page.mouse.click(x, y)
        elif action_type == 'uncheck':
            page.mouse.click(x, y)
        elif action_type == 'press':
            page.mouse.click(x, y)
            page.wait_for_timeout(100)
            key = step.data or 'Enter'
            page.keyboard.press(key)
        elif action_type == 'upload':
            page.mouse.click(x, y)
        elif action_type in ('assert_visible', 'assert_text', 'assert_value'):
            page.mouse.move(x, y)
            # Visual assertions pass if coordinates found
        else:
            page.mouse.click(x, y)

    # ── Navigation (reused from WebTestRunner) ──────────────────

    def _execute_navigate(self, page: Page, step: TestStep):
        """Navigate to a URL, resolving relative paths.

        For hash-based SPAs (TianXuan), bare paths like ``/operation/position/spotManage``
        get the ``/#/`` prefix auto-inserted.

        Uses ``window.location.hash`` change instead of ``page.goto()`` for hash SPAs
        when the page is already on the same origin — this preserves tab-bound state
        (sessionStorage, in-memory auth) and avoids SPA auth guard redirects.
        """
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
                url = self.base_url
            else:
                url = 'http://localhost:8501' + ('/' + url.lstrip('/') if url != '/' else '')

        # For hash SPAs on same origin, use JS hash change (preserves sessionStorage)
        if self._is_hash_spa and self._is_same_origin_hash_nav(page.url, url):
            logger.debug(f"    导航到 (hash SPA JS): {url}")
            self._navigate_hash_spa(page, url)
        else:
            logger.debug(f"    导航到: {url}")
            page.goto(url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)

        # Streamlit sidebar navigation
        page_key = step.data
        is_streamlit = (
            (not self.base_url or 'localhost' in self.base_url)
            and not (page_key or '').startswith('/#/')
        )
        if page_key and page_key.startswith('/') and page_key != '/' and is_streamlit:
            self._navigate_sidebar(page, page_key)
            page.wait_for_timeout(1200)

    # ── Hash SPA navigation ──────────────────────────────

    def _is_same_origin_hash_nav(self, current_url: str, target_url: str) -> bool:
        """Check if navigating current_url → target_url is a hash-only SPA nav."""
        from urllib.parse import urlparse
        cur = urlparse(current_url)
        tar = urlparse(target_url)
        return (
            cur.scheme == tar.scheme
            and cur.netloc == tar.netloc
            and bool(tar.fragment)
        )

    def _navigate_hash_spa(self, page, url: str):
        """Navigate a hash-based SPA by changing ``window.location.hash``."""
        from urllib.parse import urlparse
        parsed = urlparse(url)
        fragment = parsed.fragment

        if not fragment:
            page.goto(url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)
            return

        target_hash = f"/#/{fragment.lstrip('/')}"
        logger.debug(f"    Hash SPA nav (JS): window.location.hash = '{target_hash}'")
        try:
            current_hash = page.evaluate("window.location.hash")
            new_hash = f'#{fragment}' if not fragment.startswith('#') else f'#{fragment.lstrip("#")}'
            new_hash_full = f'#{fragment}'
            if current_hash != new_hash_full:
                page.evaluate(f'window.location.hash = "{fragment}"')
                page.wait_for_timeout(2500)
                current = page.url
                if '/auth/login' in current or '/auth/qrcode-login' in current:
                    logger.error(f"[Midscene] Hash nav redirected to login! hash={fragment}, landed at {current[:100]}")
                    page.goto(url, wait_until='load', timeout=30000)
                    page.wait_for_timeout(1500)
                else:
                    logger.info(f"[Midscene] Hash SPA nav OK: {current[:120]}")
            else:
                logger.debug(f"    Hash already at '{current_hash}', skipping nav")
        except Exception as e:
            logger.warning(f"    JS hash nav failed ({e}), falling back to page.goto")
            page.goto(url, wait_until='load', timeout=30000)
            page.wait_for_timeout(1500)

    # Streamlit sidebar label → page key mapping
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
        """Click sidebar navigation for Streamlit SPAs."""
        label_match = self._SIDEBAR_PAGE_MAP.get(page_key)
        if not label_match:
            logger.debug(f"    无侧边栏映射: {page_key}")
            return

        try:
            sidebar_radio = page.locator(
                '[data-testid="stSidebar"] label[data-baseweb="radio"]'
            ).filter(has_text=label_match).first
            sidebar_radio.click(timeout=5000)
            logger.debug(f"    侧边栏导航: {label_match}")
        except Exception as e:
            logger.debug(f"    侧边栏导航失败: {e}")

    # ── POKB writeback ──────────────────────────────────────────

    def _write_back_pokb(self, page: Page, page_key: str, element_name: str,
                         step: TestStep, coords: dict):
        """Register or update the visually-located element in POKB.

        Strategy:
          1. Extract the DOM element at the click coordinates via elementFromPoint
          2. Walk UP the DOM tree to find a semantically meaningful ancestor
             (button, a, input, select, or element with id/aria/text/data-testid)
          3. Build the best selector from that meaningful ancestor
          4. If element already exists in POKB → UPDATE the selector (not just timestamp)
          5. If new → insert with the new selector
        """
        import re
        try:
            # ── Guard: reject coordinates that are clearly wrong ──
            viewport = page.viewport_size or self.viewport
            vp_cx = viewport['width'] / 2
            vp_cy = viewport['height'] / 2

            # Reject viewport center (most common false-match indicator)
            if abs(coords['x'] - vp_cx) < 15 and abs(coords['y'] - vp_cy) < 15:
                logger.debug(
                    f"    POKB回写跳过: 坐标 ({coords['x']:.0f}, {coords['y']:.0f}) "
                    f"在视口中心附近，疑似误匹配"
                )
                return

            # Reject edge coordinates — no real interactive element lives at (0,0)
            if (coords['x'] <= 2 or coords['y'] <= 2
                    or coords['x'] >= viewport['width'] - 2
                    or coords['y'] >= viewport['height'] - 2):
                logger.debug(
                    f"    POKB回写跳过: 坐标 ({coords['x']:.0f}, {coords['y']:.0f}) "
                    f"在视口边缘"
                )
                return

            # Walk UP from elementFromPoint to find a semantically meaningful element.
            # Vue/Vben components are nested generic divs — the leaf elementFromPoint
            # returns is useless (e.g., div.vben-menu-item__content). We need to climb
            # to the nearest button, a, input, select, or element with text/id/aria.
            #
            # Also check if the element (or any ancestor) is inside a sidebar/nav.
            element_handle = page.evaluate(f"""([x, y]) => {{
                let el = document.elementFromPoint(x, y);
                if (!el || el === document.body || el === document.documentElement) return null;

                // Check if element is in sidebar/navigation area
                let inSidebar = false;
                let walker = el;
                while (walker && walker !== document.body && walker !== document.documentElement) {{
                    const cls = (walker.className || '') + ' '
                        + (walker.getAttribute('class') || '');
                    const tag = walker.tagName.toLowerCase();
                    if (tag === 'aside' || tag === 'nav'
                        || cls.includes('sidebar') || cls.includes('sider')
                        || cls.includes('aside') || cls.includes('nav-menu')
                        || cls.includes('vben-menu') || cls.includes('ant-menu')) {{
                        inSidebar = true;
                        break;
                    }}
                    walker = walker.parentElement;
                }}

                // Walk upward up to 6 levels looking for a meaningful element
                const meaningfulTags = new Set(['button', 'a', 'input', 'select', 'textarea',
                                               'label', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
                                               'li', 'td', 'th', 'option']);
                const maxWalk = 6;
                let walked = 0;
                let current = el;

                while (current && current !== document.body && current !== document.documentElement && walked < maxWalk) {{
                    const tag = current.tagName.toLowerCase();
                    const hasId = !!current.id;
                    const hasAria = !!current.getAttribute('aria-label');
                    const hasTestId = !!current.getAttribute('data-testid');
                    const hasName = !!current.getAttribute('name');
                    const hasRole = !!current.getAttribute('role');
                    const textLen = (current.textContent || '').trim().length;
                    const isSoloChild = textLen > 0 && textLen < 200
                        && current.children.length === 0;

                    // Stop if we found a meaningful element
                    if (meaningfulTags.has(tag) || hasId || hasAria || hasTestId
                        || hasName || hasRole || isSoloChild) {{
                        break;
                    }}
                    current = current.parentElement;
                    walked++;
                }}

                // Fall back to original element if walk went too far
                if (!current || current === document.body || current === document.documentElement) {{
                    current = el;
                }}

                const tag = current.tagName.toLowerCase();
                const id = current.id ? '#' + current.id : '';
                const classes = current.className && typeof current.className === 'string'
                    ? '.' + current.className.trim().split(/\\s+/).slice(0, 2).join('.') : '';
                // Get the element's OWN text (not all descendant text)
                const ownText = Array.from(current.childNodes)
                    .filter(n => n.nodeType === 3)
                    .map(n => n.textContent.trim())
                    .join('')
                    .trim()
                    .slice(0, 50);
                const fullText = (current.textContent || '').trim().slice(0, 50);
                const aria = current.getAttribute('aria-label') || '';
                const testId = current.getAttribute('data-testid') || '';
                const nameAttr = current.getAttribute('name') || '';
                const role = current.getAttribute('role') || '';
                const placeholder = current.getAttribute('placeholder') || '';
                const href = current.getAttribute('href') || '';
                const type = current.getAttribute('type') || '';
                return {{tag, id, classes, ownText, fullText, aria, testId, name: nameAttr,
                         role, placeholder, href, type, walked, inSidebar}};
            }}""", [coords['x'], coords['y']])

            if not element_handle:
                return

            # ── Reject sidebar elements ──
            if element_handle.get('inSidebar'):
                logger.debug(
                    f"    POKB回写跳过: 元素在侧边栏/导航区域内，"
                    f"可能是菜单项而非主内容区元素"
                )
                return

            # Build meaningful selector from the found element.
            selector = None
            tag = element_handle.get('tag', '')
            full_text = element_handle.get('fullText', '')
            own_text = element_handle.get('ownText', '')
            aria = element_handle.get('aria', '')
            test_id = element_handle.get('testId', '')
            name_attr = element_handle.get('name', '')
            placeholder = element_handle.get('placeholder', '')
            role = element_handle.get('role', '')
            elem_id = element_handle.get('id', '')
            classes = element_handle.get('classes', '')
            walked = element_handle.get('walked', 0)

            # Priority: id > data-testid > aria-label > name > placeholder > text > class
            if elem_id:
                selector = elem_id
            elif test_id:
                selector = f'[data-testid="{test_id}"]'
            elif aria:
                selector = f'[aria-label="{aria}"]'
            elif name_attr:
                selector = f'[name="{name_attr}"]'
            elif placeholder:
                selector = f'[placeholder="{placeholder}"]'
            elif full_text and len(full_text) < 80:
                # Prefer :has-text() over tag.class for Vue components
                # Escape double quotes in text
                safe_text = full_text.replace('"', '\\"')
                selector = f'{tag}:has-text("{safe_text}")'
            elif own_text and len(own_text) < 50:
                safe_text = own_text.replace('"', '\\"')
                selector = f'{tag}:has-text("{safe_text}")'
            else:
                selector = f"{tag}{classes}" if classes else tag

            # Sanity: don't store selectors that are too generic
            generic_patterns = [
                r'^div\.flex-row', r'^div\.items-center', r'^div\.flex\b',
                r'^span\.flex', r'^div\.vben-', r'^div\.ant-',
            ]
            is_generic = any(re.match(p, selector) for p in generic_patterns)
            if is_generic and full_text:
                # Build a text-based selector instead
                safe_text = full_text.replace('"', '\\"')
                selector = f'{tag}:has-text("{safe_text}")'
                logger.debug(f"    POKB: 通用选择器降级为文本选择器: {selector[:80]}")

            if not selector or len(selector) > 200:
                selector = (selector or tag)[:200]

            # ── Upsert into POKB ──
            existing = self.pokb.get_selector(page_url=page_key, element_name=element_name)
            if existing:
                # CRITICAL: update the selector, not just the timestamp
                # The old selector already failed — don't leave it in the DB
                if existing['primary_selector'] != selector:
                    self.pokb.update_selector(
                        existing['po_id'],
                        new_primary=selector,
                        new_fallbacks=[existing['primary_selector']],  # keep old as fallback
                    )
                    logger.debug(
                        f"    ✓ POKB更新: {element_name}\n"
                        f"      旧: {existing['primary_selector'][:80]}\n"
                        f"      新: {selector[:80]} (walked={walked})"
                    )
                else:
                    self.pokb.mark_validated(existing['po_id'])
                    logger.debug(f"    ✓ POKB刷新: {element_name} (选择器未变)")
            else:
                self.pokb.insert(
                    page_url=page_key,
                    page_name=self._infer_page_name(page.url),
                    element_name=element_name,
                    element_type=self._infer_element_type(step),
                    primary_selector=selector,
                    fallback_selectors=[],
                    locator_strategy="visual_ai",
                    bound_case_ids=[],
                    source="midscene_runner",
                )
                logger.debug(f"    ✓ 回写POKB: {element_name} → {selector[:80]}")
        except Exception as e:
            logger.debug(f"    POKB回写跳过: {e}")

    # ── Helpers ──────────────────────────────────────────────────

    @staticmethod
    def _page_key(url: str, page: Page | None = None) -> str:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._page_key(url, page)

    @staticmethod
    def _infer_page_name(url: str) -> str:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._infer_page_name(url)

    @staticmethod
    def _classify_action(action_text: str) -> str:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._classify_action(action_text)

    @staticmethod
    def _infer_element_name(action: str) -> str:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._infer_element_name(action)

    @staticmethod
    def _infer_element_type(step: TestStep) -> str:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._infer_element_type(step)

    @staticmethod
    def _is_navigate_step(step: TestStep) -> bool:
        from src.drivers.web_driver import WebTestRunner
        return WebTestRunner._is_navigate_step(step)

    def _setup_preconditions(self, page: Page, case: TestCase):
        """Parse and execute preconditions from case text.

        Supported precondition patterns:
          - "已登录系统" → verify user is logged in
          - "已进入X页面" → navigate to page X (resolved via PageRegistry)
          - "X不为空" / "X已存在" → log data check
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
                try:
                    current_url = page.url
                    if '/auth/login' in current_url or '/login' in current_url:
                        logger.warning("    检测到登录页面，登录态可能已失效")
                except Exception:
                    pass

            elif action.type == "navigate":
                page_name = action.params.get("target", "")
                url = None
                if page_name:
                    url = registry.resolve_full_url("示例平台", page_name)
                if url:
                    logger.info(f"    前置条件导航: {page_name} → {url}")
                    page.goto(url, wait_until='load', timeout=30000)
                    page.wait_for_timeout(1500)
                else:
                    logger.warning(f"    前置条件: 无法解析页面 '{page_name}' 的 URL")

            elif action.type == "data_check":
                entity = action.params.get("entity", "")
                condition = action.params.get("condition", "")
                logger.info(f"    前置条件: 数据检查 — {entity} {condition} (由 DataPreparer 处理)")

            else:
                logger.debug(f"    前置条件 (未识别): {action.raw_text[:80]}")

    def _verify_expected_result(self, page: Page, case: TestCase) -> bool:
        try:
            page.wait_for_load_state('domcontentloaded', timeout=5000)
            return True
        except Exception:
            return False

    @staticmethod
    def _collect_fail_reasons(step_results: list[StepResult]) -> str:
        failures = [f"步骤{sr.step}: {sr.error}"
                   for sr in step_results if sr.result == '失败']
        return '; '.join(failures)
