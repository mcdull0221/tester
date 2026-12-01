"""Session Manager — shared Playwright browser session across multiple test cases.

Architecture
============

Streamlit runs inside an asyncio event loop, and Playwright's sync API refuses
to start when it detects one.  ALL Playwright interactions (launch, CDP connect,
page creation) MUST happen in a worker thread that has no event loop.

**Thread model**::

    Streamlit thread          Worker thread
    ───────────────          ─────────────
    SessionManager.start() ──► _start_impl()        # launch browser
    .check_login_status() ──► CDP connect → check
    .confirm_login()      ──► CDP connect → save auth
    .stop()               ──► CDP connect → close

    ExecutionSession()    ──► __init__()            # create PW + CDP + context
    .new_page()                (same thread)        # create page
    runner.execute_case()      (same thread)        # run test
    .stop()                    (same thread)        # cleanup

Key rule: Playwright Browser / Context / Page objects are thread-bound via
greenlets.  Objects created in worker thread X can only be used from X.
The ``_run_in_worker_thread()`` helper bridges the two worlds — it dispatches
a callable to a fresh daemon thread, waits for the result, and propagates
exceptions back to the caller.

``SessionManager`` only stores thread-safe metadata:
- ``_login_ws_endpoint`` — CDP URL (a plain string)
- ``_started`` — boolean flag
- ``_browser_is_open`` — boolean flag

All actual Playwright objects live inside ``ExecutionSession`` which is
created, used, and destroyed entirely within a single worker thread.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional, TypeVar

from playwright.sync_api import (
    sync_playwright,
    Browser,
    BrowserContext,
    Page,
)
from loguru import logger

from src.drivers.login_manager import LoginManager


# ── Module-level lock: only one SessionManager connects to the same port ──
import threading as _threading
_cdp_lock: _threading.Lock = _threading.Lock()

_T = TypeVar("_T")


def _run_in_worker_thread(fn, *args, **kwargs) -> _T:
    """Execute *fn* in a fresh daemon thread and return its result.

    Streamlit wraps script execution in an asyncio event loop, and
    ``sync_playwright()`` refuses to start when it detects one.  By
    dispatching to a worker thread we bypass the loop entirely — the
    thread has no loop until Playwright creates its own internally.

    Exceptions in *fn* are propagated back to the caller.
    """
    result_box: list[_T] = []
    error_box: list[Exception] = []

    def _runner() -> None:
        try:
            result_box.append(fn(*args, **kwargs))
        except Exception as exc:
            error_box.append(exc)

    t = _threading.Thread(target=_runner, daemon=True, name="pw-worker")
    t.start()
    t.join()

    if error_box:
        raise error_box[0]
    return result_box[0]


# ─────────────────────────────────────────────────────────────
# SessionManager — browser lifecycle only, no PW objects stored
# ─────────────────────────────────────────────────────────────

class SessionManager:
    """Manage the browser *process* lifecycle (launch / stop) and auth state.

    Does NOT hold Playwright objects directly — those are thread-bound.
    For actual test execution, use :class:`ExecutionSession` which creates
    its own PW objects via CDP in a worker thread.
    """

    def __init__(
        self,
        *,
        headless: bool = False,
        viewport: dict | None = None,
        browser_type: str = "chromium",
        base_url: str = "",
        login_manager: LoginManager | None = None,
    ):
        self._headless = headless
        self._viewport = viewport or {"width": 1920, "height": 1080}
        self._browser_type = browser_type
        self._base_url = base_url
        self._login_manager = login_manager

        self._started = False
        self._browser_is_open = False
        self._pw_keepalive: object = None  # prevents driver GC killing the browser

        # Thread-safe metadata (strings / bools only — no PW objects)
        self._login_ws_endpoint: str | None = None  # CDP URL

    # ── Properties ──────────────────────────────────────

    @property
    def cdp_endpoint(self) -> str | None:
        """CDP debug URL for reconnecting to the browser from any thread."""
        return self._login_ws_endpoint

    @property
    def is_waiting_for_login(self) -> bool:
        """True if browser is open but we don't have valid auth yet."""
        return self._started and self._browser_is_open and not self._has_auth_state()

    @property
    def is_started(self) -> bool:
        return self._started

    def _has_auth_state(self) -> bool:
        """Check if a saved auth state file exists and has meaningful content.

        TianXuan stores auth tokens in localStorage (not cookies), so we
        check both cookies AND localStorage origins.
        """
        if not self._login_manager or not self._login_manager.is_configured():
            return False
        try:
            state = json.loads(
                self._login_manager.storage_path.read_text(encoding='utf-8')
            )
            # Check cookies first
            if state.get("cookies"):
                return True
            # Check localStorage (TianXuan stores tokens here)
            origins = state.get("origins", [])
            for origin in origins:
                items = origin.get("localStorage", [])
                if items:
                    return True
            return False
        except Exception:
            return False

    def load_auth_state(self) -> dict | None:
        """Load the saved auth state as a dict, or None."""
        if not self._has_auth_state():
            return None
        try:
            return json.loads(
                self._login_manager.storage_path.read_text(encoding='utf-8')
            )
        except Exception:
            return None

    def get_current_storage_state(self) -> dict | None:
        """Get the current browser's storage state (cookies + localStorage).

        This captures the LIVE browser state via CDP, including any cookies
        set during the current session.
        """
        if not self._login_ws_endpoint:
            return None
        try:
            import sys as _sys
            if _sys.platform == 'win32':
                import asyncio as _asyncio
                if 'Proactor' not in type(_asyncio.get_event_loop_policy()).__name__:
                    _asyncio.set_event_loop_policy(_asyncio.WindowsProactorEventLoopPolicy())

            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.connect_over_cdp(self._login_ws_endpoint)
                contexts = browser.contexts
                if contexts:
                    state = contexts[0].storage_state()
                    browser.close()
                    return state
                browser.close()
        except Exception:
            pass
        return None

    # ── Lifecycle ───────────────────────────────────────

    def start(self) -> None:
        """Launch browser and handle initial auth (in worker thread)."""
        if self._started:
            logger.warning("[SessionManager] Already started, skipping")
            return

        logger.info(
            f"[SessionManager] Starting — headless={self._headless}, "
            f"browser={self._browser_type}"
        )

        _run_in_worker_thread(self._start_impl)

    def _start_impl(self) -> None:
        """Actual browser launch — runs in worker thread (no asyncio loop)."""

        # Windows: ensure ProactorEventLoop for Playwright subprocess
        import sys as _sys
        if _sys.platform == 'win32':
            import asyncio as _asyncio
            _policy_type = type(_asyncio.get_event_loop_policy()).__name__
            if 'Proactor' not in _policy_type:
                try:
                    _asyncio.set_event_loop_policy(
                        _asyncio.WindowsProactorEventLoopPolicy()
                    )
                except Exception:
                    pass

        pw = sync_playwright().start()

        # Pick a random port for CDP re-connect
        import socket as _socket
        with _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM) as s:
            s.bind(('', 0))
            cdp_port = s.getsockname()[1]
        debug_url = f"http://127.0.0.1:{cdp_port}"

        # Keep a reference to the Playwright instance — if it's GC'd
        # (worker thread exits → local gone), the driver process dies
        # and takes the browser with it.
        self._pw_keepalive = pw

        # Launch browser with CDP port
        launch_args = [f"--remote-debugging-port={cdp_port}"]
        if self._browser_type == "edge":
            browser = pw.chromium.launch(
                channel="msedge", headless=self._headless, args=launch_args
            )
        else:
            launcher = getattr(pw, self._browser_type, pw.chromium)
            browser = launcher.launch(headless=self._headless, args=launch_args)

        self._login_ws_endpoint = debug_url
        self._browser_is_open = True
        logger.debug(f"[SessionManager] CDP endpoint: {debug_url}")

        # ── Authenticate ──
        if self._login_manager and self._login_manager.is_configured():
            if self._has_auth_state():
                logger.info("[SessionManager] Cached auth state detected")
            elif not self._headless:
                logger.info(
                    "[SessionManager] No valid auth — opening login page "
                    "in default context for interactive login..."
                )
                # CRITICAL: Use browser's DEFAULT context, NOT browser.new_context().
                # browser.new_context() opens a SECOND Chrome window in headed mode.
                # The default context is already visible to the user.
                contexts = browser.contexts
                context = contexts[0] if contexts else browser.new_context(
                    viewport=self._viewport,
                    ignore_https_errors=True,
                )
                page = context.new_page()

                login_path = self._login_manager._get_login_path()
                login_url = self._login_manager._resolve_url(login_path)
                logger.info(f"[SessionManager] Opening login page: {login_url}")
                page.goto(login_url, wait_until='load', timeout=30000)
                page.wait_for_timeout(3000)

                # Pre-fill credentials for slider login
                if login_path == '/#/auth/login':
                    try:
                        page.locator('input[placeholder*="用户名"]').fill(os.getenv('TEST_USERNAME', ''))
                        page.locator('input[placeholder*="密码"]').fill(os.getenv('TEST_PASSWORD', ''))
                        logger.info("[SessionManager] Pre-filled credentials")
                    except Exception:
                        pass

                logger.info(
                    "[SessionManager] Login page open — waiting for manual confirmation"
                )
                self._started = True
                return
            else:
                logger.warning(
                    "[SessionManager] Headless mode with expired auth — "
                    "auto-login will likely fail (captcha unsolvable). "
                    "Consider running in headed mode first to refresh auth."
                )
                self._login_manager.ensure_authenticated(browser)

        self._started = True
        logger.info("[SessionManager] Started — browser ready")

    def stop(self) -> None:
        """Close the browser process (via CDP in worker thread)."""
        if not self._started:
            return

        logger.info("[SessionManager] Stopping browser...")

        if self._login_ws_endpoint:
            try:
                _run_in_worker_thread(self._stop_via_cdp)
            except Exception:
                logger.exception("[SessionManager] CDP stop failed")

        self._started = False
        self._browser_is_open = False
        self._login_ws_endpoint = None
        self._pw_keepalive = None
        logger.info("[SessionManager] Stopped")

    def _stop_via_cdp(self) -> None:
        """Close browser via CDP — runs in worker thread."""
        p = sync_playwright().start()
        try:
            cdp_browser = p.chromium.connect_over_cdp(self._login_ws_endpoint)
            cdp_browser.close()
        except Exception:
            pass  # Browser may already be closed (Ctrl+C, Node.js cleanup, etc.)
        finally:
            p.stop()

    # ── Interactive login helpers ───────────────────────

    def check_login_status(self) -> str:
        """Check whether the user has logged in on the login page.

        Runs in a worker thread (avoids Streamlit's asyncio loop).

        Returns:
            ``"logged_in"``, ``"on_login_page"``, or ``"no_page"``.
        """
        if not self._login_ws_endpoint:
            return "no_page"

        with _cdp_lock:
            try:
                return _run_in_worker_thread(self._check_login_status_impl)
            except Exception:
                logger.exception("[SessionManager] check_login_status failed")
                return "no_page"

    def _check_login_status_impl(self) -> str:
        """CDP connect → check page URLs. Runs in worker thread."""
        p = sync_playwright().start()
        try:
            cdp_browser = p.chromium.connect_over_cdp(self._login_ws_endpoint)
            for ctx in cdp_browser.contexts:
                for pg in ctx.pages:
                    url = pg.url
                    if '/auth/login' in url or '/auth/qrcode-login' in url:
                        return "on_login_page"
                    # Don't return here — check ALL pages in ALL contexts
                    # before concluding the user is logged in.
            return "logged_in"
        finally:
            p.stop()

    def confirm_login(self) -> bool:
        """Save auth state from the browser after manual login.

        Runs in a worker thread.  Saves cookies/localStorage to the
        auth_state.json file so :class:`ExecutionSession` can load it.

        Returns True on success.
        """
        if not self._login_manager:
            logger.warning("[SessionManager] No LoginManager — cannot confirm login")
            return False
        if not self._login_ws_endpoint:
            logger.warning(
                "[SessionManager] No CDP endpoint — browser may not be running"
            )
            return False

        logger.info(
            f"[SessionManager] confirm_login: re-connecting via CDP "
            f"{self._login_ws_endpoint}"
        )

        with _cdp_lock:
            try:
                _run_in_worker_thread(self._save_auth_via_cdp)
                logger.info("[SessionManager] Auth state saved successfully")
                return True
            except Exception:
                logger.exception("[SessionManager] Failed to save auth state")
                return False

    def _save_auth_via_cdp(self) -> None:
        """CDP connect → save storage state. Runs in worker thread."""
        p = sync_playwright().start()
        try:
            cdp_browser = p.chromium.connect_over_cdp(self._login_ws_endpoint)
            contexts = cdp_browser.contexts
            logger.info(
                f"[SessionManager] CDP connected: {len(contexts)} context(s)"
            )

            if not contexts:
                logger.warning("[SessionManager] No contexts via CDP")
                return

            # Find the logged-in context — try URL first, then localStorage, then cookies
            target_ctx = None
            for ctx in contexts:
                try:
                    for pg in ctx.pages:
                        url = pg.url
                        if url and '/auth/login' not in url and '/auth/qrcode-login' not in url and url != 'about:blank':
                            logger.info(
                                f"[SessionManager] Found logged-in page: {url[:80]}"
                            )
                            target_ctx = ctx
                            break
                except Exception:
                    continue
                if target_ctx:
                    break

            if not target_ctx:
                # Fallback: check localStorage
                for ctx in contexts:
                    try:
                        state = ctx.storage_state()
                        for origin in state.get("origins", []):
                            for item in origin.get("localStorage", []):
                                name = item.get("name", "")
                                if "token" in name.lower() or "access" in name.lower():
                                    logger.info(
                                        f"[SessionManager] Found auth in localStorage: {name}"
                                    )
                                    target_ctx = ctx
                                    break
                            if target_ctx:
                                break
                    except Exception:
                        continue

            if not target_ctx:
                # Final fallback: use the last context
                target_ctx = contexts[-1]
                logger.debug(
                    "[SessionManager] Using last context (fallback)"
                )

            state = target_ctx.storage_state()
            cookie_count = len(state.get("cookies", []))
            origin_count = len(state.get("origins", []))
            logger.info(
                f"[SessionManager] Saving storage_state: "
                f"{cookie_count} cookies, "
                f"{origin_count} origins"
            )

            self._login_manager.storage_path.parent.mkdir(
                parents=True, exist_ok=True
            )
            self._login_manager.storage_path.write_text(
                json.dumps(state, ensure_ascii=False, indent=2),
                encoding='utf-8',
            )
        finally:
            p.stop()


# ─────────────────────────────────────────────────────────────
# ExecutionSession — per-execution PW objects in worker thread
# ─────────────────────────────────────────────────────────────

class ExecutionSession:
    """Holds Playwright objects for a single test execution.

    MUST be created inside a worker thread (via ``_run_in_worker_thread``).
    Provides the same ``new_page()`` / ``close_page()`` interface that
    runners expect, so they work without modification.

    **REUSES the existing browser context** — after the user manually logs
    in, we connect to that same context so new pages (tabs) open in the
    same window with the login session intact.  Does NOT create a new
    ``BrowserContext`` (which would look like a new Chrome window).

    **Key design decision**: When a logged-in page exists, we *navigate* that
    existing page to the target URL instead of creating a new blank tab.
    This preserves tab-bound state (sessionStorage, in-memory SPA state)
    that would be lost in a fresh tab, preventing auth-guard redirects.
    """

    def __init__(
        self,
        cdp_endpoint: str,
        auth_state: dict | None = None,
        viewport: dict | None = None,
        debug: bool = False,
    ):
        self._viewport = viewport or {"width": 1920, "height": 1080}
        self._own_context = False  # True only if we created the context
        self._active_pages: set[Page] = set()
        self._debug = debug

        self._pw = sync_playwright().start()
        self._cdp_browser = self._pw.chromium.connect_over_cdp(cdp_endpoint)

        # ── Find the logged-in context (TianXuan stores auth in localStorage) ──
        existing_contexts = self._cdp_browser.contexts
        logger.info(
            f"[ExecutionSession] CDP connected: {len(existing_contexts)} context(s)"
        )

        # ── Diagnostic: log all pages in all contexts ──
        if self._debug:
            for ci, ctx in enumerate(existing_contexts):
                for pi, pg in enumerate(ctx.pages):
                    try:
                        logger.info(
                            f"[ExecutionSession:DEBUG] ctx[{ci}].page[{pi}] url={pg.url} "
                            f"title={pg.title()[:60]}"
                        )
                    except Exception:
                        logger.info(
                            f"[ExecutionSession:DEBUG] ctx[{ci}].page[{pi}] url={pg.url} (title unavailable)"
                        )

        # ── CRITICAL: capture the existing logged-in PAGE, not just the context ──
        # We navigate THIS page to targets instead of creating blank tabs,
        # because new blank tabs lack sessionStorage and other tab-bound state
        # that TianXuan's auth guard checks.
        self._existing_logged_in_page: Page | None = None
        target_ctx = None

        for ctx in existing_contexts:
            try:
                # Check if any page in this context is NOT on the login page.
                for pg in ctx.pages:
                    url = pg.url
                    if url and '/auth/login' not in url and '/auth/qrcode-login' not in url:
                        logger.info(
                            f"[ExecutionSession] Found logged-in page: {url[:80]}"
                        )
                        target_ctx = ctx
                        self._existing_logged_in_page = pg
                        break
                if target_ctx:
                    break
            except Exception:
                continue

        if not target_ctx:
            # Fallback: check localStorage for any token
            for ctx in existing_contexts:
                try:
                    state = ctx.storage_state()
                    for origin in state.get("origins", []):
                        items = origin.get("localStorage", [])
                        for item in items:
                            name = item.get("name", "")
                            if "token" in name.lower() or "access" in name.lower():
                                logger.info(
                                    f"[ExecutionSession] Found token in localStorage: {name}"
                                )
                                target_ctx = ctx
                                break
                        if target_ctx:
                            break
                except Exception:
                    continue

        if not target_ctx:
            # Final fallback: check cookies
            for ctx in existing_contexts:
                try:
                    if ctx.cookies():
                        logger.info(
                            f"[ExecutionSession] Found context with "
                            f"{len(ctx.cookies())} cookies"
                        )
                        target_ctx = ctx
                        break
                except Exception:
                    continue

        if target_ctx:
            self._context = target_ctx
            self._own_context = False
            if self._existing_logged_in_page:
                logger.info(
                    "[ExecutionSession] Reusing existing logged-in context + page "
                    "(will navigate this page to target)"
                )
            else:
                logger.info("[ExecutionSession] Reusing existing logged-in context (no logged-in page found)")
        elif existing_contexts:
            # No logged-in pages, but the default context exists — reuse it
            self._context = existing_contexts[0]
            self._own_context = False
            logger.info("[ExecutionSession] Reusing default context (no logged-in tabs detected)")
        elif auth_state:
            # No existing context — create one with saved auth state
            context_kwargs: dict = {"viewport": self._viewport}
            context_kwargs["storage_state"] = auth_state
            self._context = self._cdp_browser.new_context(**context_kwargs)
            self._own_context = True
            logger.info("[ExecutionSession] Created new context with auth state")
        else:
            # Last resort: empty new context
            self._context = self._cdp_browser.new_context(
                viewport=self._viewport
            )
            self._own_context = True
            logger.info("[ExecutionSession] Created new context (no auth)")

        logger.info("[ExecutionSession] Ready")

    @property
    def is_started(self) -> bool:
        """Always True once created — runners check this to detect session mode."""
        return True

    def new_page(self) -> Page:
        """Create a new page for test execution.

        **Strategy**: If an existing logged-in page was captured during init,
        navigate THAT page (preserving tab-bound sessionStorage and in-memory
        state).  Only create a new blank tab as fallback when no existing
        logged-in page is available.
        """
        if self._existing_logged_in_page is not None:
            page = self._existing_logged_in_page
            self._existing_logged_in_page = None  # Only reuse once
            self._active_pages.add(page)
            logger.info(
                f"[ExecutionSession] Reusing existing logged-in page: "
                f"{page.url[:80]} ({len(self._active_pages)} active)"
            )
            return page
        else:
            page = self._context.new_page()
            self._active_pages.add(page)
            logger.info(
                f"[ExecutionSession] New page ({len(self._active_pages)} active)"
            )
            return page

    def close_page(self, page: Page) -> None:
        """Close a page after a test case completes."""
        try:
            page.close()
        except Exception:
            pass
        self._active_pages.discard(page)

    def stop(self) -> None:
        """Close only OUR pages.  Do NOT close the shared browser context
        (that's the user's logged-in window).
        """
        logger.info(
            f"[ExecutionSession] Stopping — "
            f"{len(self._active_pages)} active page(s)"
        )
        for page in list(self._active_pages):
            try:
                page.close()
            except Exception:
                pass
        self._active_pages.clear()

        # Only close the context if we created it (fallback case)
        if self._own_context:
            try:
                self._context.close()
            except Exception:
                pass

        # p.stop() disconnects CDP — does NOT kill the browser process
        self._pw.stop()
        logger.info("[ExecutionSession] Stopped")
