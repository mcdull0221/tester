"""Login Manager — handles platform authentication before test execution.

Uses Playwright storageState to cache browser auth (cookies + localStorage)
so that login happens once and subsequent tests reuse the session.

Supported platforms:
  - tianxuan: 示例平台 (app.example.com) — slider captcha + credentials
"""
from __future__ import annotations

import base64
import json
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional
from urllib import request as url_request, error as url_error

from loguru import logger
from playwright.sync_api import Browser


# Token will be refreshed if it expires within this many minutes
_TOKEN_EXPIRY_BUFFER_MINUTES = 5

# HTTP timeout for API probe (seconds)
_PROBE_TIMEOUT_SECONDS = 10


class LoginManager:
    """Manage external platform login sessions via Playwright storageState."""

    def __init__(self, base_url: str = "", storage_path: str = "data/auth_state.json"):
        self.base_url = base_url
        self.storage_path = Path(storage_path)
        self._platform = self._detect_platform(base_url)

    # ── Platform detection ────────────────────────────────

    @staticmethod
    def _detect_platform(url: str) -> Optional[str]:
        """Identify target platform from URL. Returns 'tianxuan' or None."""
        if not url:
            return None
        if 'example.com' in url:
            return 'tianxuan'
        if 'localhost' in url or '127.0.0.1' in url:
            return None
        # Unknown external URL — treat as needing auth
        if url.startswith(('http://', 'https://')):
            return 'tianxuan'  # default to tianxuan flow for now
        return None

    @property
    def platform(self) -> Optional[str]:
        return self._platform

    def is_configured(self) -> bool:
        """Whether this runner needs login (external platforms only)."""
        return self._platform is not None

    # ── Auth state management ──────────────────────────────

    def is_authenticated(self) -> bool:
        """Check whether a valid (non-expired) cached auth state exists.

        Checks in order:
          1. File exists
          2. JWT expiry — decodes access_token, checks exp claim
          3. API probe — lightweight HTTP call to verify server accepts the token

        Returns False if any check fails.
        """
        if not self.storage_path.exists():
            return False

        try:
            state = json.loads(self.storage_path.read_text(encoding='utf-8'))
        except (json.JSONDecodeError, OSError):
            return False

        # ── Extract the access_token ──
        token_value = self._extract_token(state)
        if not token_value:
            logger.info("[LoginManager] No access_token found in auth state")
            return False

        # ── Check JWT expiry ──
        expiry = self._decode_jwt_exp(token_value)
        if expiry is not None:
            now = datetime.now(timezone.utc)
            buffer_time = timedelta(minutes=_TOKEN_EXPIRY_BUFFER_MINUTES)
            if now >= expiry - buffer_time:
                logger.info(
                    f"[LoginManager] Token expired or expiring soon "
                    f"(expiry: {expiry.isoformat()}, now: {now.isoformat()})"
                )
                return False
            logger.debug(
                f"[LoginManager] Token valid until {expiry.isoformat()} "
                f"({(expiry - now).total_seconds() / 3600:.1f}h remaining)"
            )
        else:
            # Could not decode JWT — fall back to API probe
            logger.debug("[LoginManager] Could not decode JWT exp, falling back to API probe")

        # ── API probe to verify server still accepts the token ──
        if not self._probe_token_validity(state, token_value):
            logger.info("[LoginManager] API probe failed — token rejected by server")
            return False

        return True

    # ── Token helpers ─────────────────────────────────────

    def _extract_token(self, state: dict) -> Optional[str]:
        """Extract access_token from Playwright storageState dict.

        Handles multiple storage formats:
        - Simple key-value: ``{"name": "access_token", "value": "..."}``
        - Nested JSON wrapper (tianxuan/Calicat): ``{"name": "fk-web-play-...",
          "value": "{\"accessToken\":\"...\"}"}``
        - Cookie-based: ``{"name": "token", "value": "..."}``
        """
        for origin in state.get('origins', []):
            for item in origin.get('localStorage', []):
                name = item.get('name', '')
                raw = item.get('value', '')
                # 1. Direct token key
                if name == 'access_token':
                    return raw
                # 2. TianXuan / fk-web-play wrapper — JSON with accessToken/access_token
                if 'access' in name.lower() and raw:
                    try:
                        data = json.loads(raw) if isinstance(raw, str) else raw
                        if isinstance(data, dict):
                            for key in ('accessToken', 'access_token', 'token'):
                                if data.get(key):
                                    return data[key]
                    except (json.JSONDecodeError, TypeError):
                        pass
        # 3. Cookie fallback
        for cookie in state.get('cookies', []):
            if 'token' in cookie.get('name', '').lower():
                return cookie.get('value')
        return None

    def _decode_jwt_exp(self, token: str) -> Optional[datetime]:
        """Decode JWT payload and extract `exp` claim as UTC datetime.

        Returns None if the token is not a valid JWT or exp is missing.
        """
        try:
            parts = token.split('.')
            if len(parts) < 2:
                return None
            # JWT payload is the second segment
            payload_b64 = parts[1]
            # Fix padding
            padding = 4 - len(payload_b64) % 4
            if padding != 4:
                payload_b64 += '=' * padding
            payload_bytes = base64.urlsafe_b64decode(payload_b64)
            payload = json.loads(payload_bytes)
            exp = payload.get('exp')
            if exp is None:
                return None
            return datetime.fromtimestamp(exp, tz=timezone.utc)
        except Exception:
            return None

    def _probe_token_validity(self, state: dict, token_value: str) -> bool:
        """Send a lightweight HTTP request to verify the token is accepted.

        Tries multiple known-working endpoints in order:
          1. ``{base_url}/star_tian_xuan/sys/menu/nav/tree`` (menu API)
          2. ``{base_url}/api/currentUser`` (standard fallback)

        Returns True on 2xx, False on 401/403, True on 404 (assume server issue).
        """
        if not self.base_url:
            return True  # No base_url to probe — assume valid

        # Strip URL fragment (#...) — it is never sent to the server
        base = self.base_url.split('#')[0].rstrip('/')

        endpoints = [
            '/star_tian_xuan/sys/menu/nav/tree',
            '/api/currentUser',
        ]

        for path in endpoints:
            probe_url = base + path
            logger.debug(f"[LoginManager] Probing token validity: {probe_url}")

            req = url_request.Request(probe_url, method='GET')
            req.add_header('Authorization', f'Bearer {token_value}')
            req.add_header('Accept', 'application/json')

            try:
                resp = url_request.urlopen(req, timeout=_PROBE_TIMEOUT_SECONDS)
                if 200 <= resp.status < 300:
                    # ⚠️ TianXuan returns HTTP 200 even on auth failure,
                    #     embedding the error as {"ok":0,"code":"401"} in JSON.
                    #     We must inspect the body to distinguish real success.
                    body_bytes = resp.read()
                    body_str = body_bytes.decode('utf-8', errors='replace')
                    try:
                        body = json.loads(body_str)
                        if isinstance(body, dict):
                            ok = body.get('ok')
                            code = str(body.get('code', ''))
                            if ok == 0 or code == '401':
                                logger.info(
                                    f"[LoginManager] API probe token rejected "
                                    f"(body: ok={ok}, code={code}) via {path}"
                                )
                                return False
                    except (json.JSONDecodeError, TypeError):
                        pass  # Not JSON — treat 2xx as success
                    logger.debug(f"[LoginManager] API probe OK ({resp.status}) via {path}")
                    return True
                logger.warning(f"[LoginManager] API probe unexpected status {resp.status} via {path}")
            except url_error.HTTPError as e:
                if e.code in (401, 403):
                    logger.info(f"[LoginManager] API probe rejected (HTTP {e.code}) via {path}")
                    return False
                # 404, 5xx — server issue, not token issue; try next
                logger.debug(f"[LoginManager] API probe {e.code} via {path}, trying next")
            except Exception as e:
                logger.debug(f"[LoginManager] API probe error via {path}: {e}, trying next")

        # All endpoints errored (network/server issues) — assume token valid
        logger.warning("[LoginManager] All API probes failed — assuming token valid")
        return True

    def _save_state(self, browser: Browser) -> None:
        """Save browser storageState to disk."""
        contexts = browser.contexts
        if not contexts:
            logger.warning("[LoginManager] No browser contexts to save state from")
            return
        state = contexts[0].storage_state()
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self.storage_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding='utf-8')
        logger.info(f"[LoginManager] Auth state saved to {self.storage_path}")

    # ── Main entry point ──────────────────────────────────

    def ensure_authenticated(self, browser: Browser) -> dict | None:
        """Ensure the browser has a valid authenticated session.

        Returns the storage_state dict if authentication is configured and
        successful, or None if this runner doesn't need auth (localhost).

        The caller should use the returned state to create a browser context:
            context = browser.new_context(storage_state=auth_state)
        """
        if not self.is_configured():
            return None

        if self.is_authenticated():
            logger.info("[LoginManager] Loading cached auth state, skipping login")
            return json.loads(self.storage_path.read_text(encoding='utf-8'))

        logger.info(f"[LoginManager] No valid auth state, performing {self._platform} login...")
        if self._platform == 'tianxuan':
            self._login_tianxuan(browser)
            return json.loads(self.storage_path.read_text(encoding='utf-8'))
        else:
            logger.warning(f"[LoginManager] Unknown platform '{self._platform}', skipping login")
            return None

    # ── 示例平台 login flow ─────────────────────────────────

    def _login_tianxuan(self, browser: Browser) -> None:
        """Execute the 示例平台 login flow.

        **IMPORTANT**: The slider captcha auto-drag is known to be unreliable
        (tianxuan detection logic changes). When auth_state is stale, prefer
        running ``scripts/crawl_full.py`` which opens a visible browser and
        waits for a human to complete the captcha manually.

        This method is safe to call only in headful (visible browser) mode.
        """
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            ignore_https_errors=True,
        )
        page = context.new_page()

        try:
            # Step 1: Navigate to login page (auto-detected: dev→slider, prod→QR code)
            login_url = self._resolve_url(self._get_login_path())
            logger.info(f"[LoginManager] Navigating to {login_url}")
            page.goto(login_url, wait_until='load', timeout=30000)
            page.wait_for_timeout(5000)

            # Step 2: Verify credentials are auto-filled
            form_data = page.evaluate('''() => {
                const inputs = document.querySelectorAll('input');
                const data = {};
                inputs.forEach(i => { if (i.name) data[i.name] = i.value; });
                return data;
            }''')
            logger.info(f"[LoginManager] Form data: {form_data}")

            if not form_data.get('username') or not form_data.get('password'):
                # Fill manually if not auto-filled
                logger.info("[LoginManager] Credentials not auto-filled, filling manually")
                page.locator('input[placeholder*="用户名"]').fill(os.getenv('TEST_USERNAME', ''))
                page.locator('input[placeholder*="密码"]').fill(os.getenv('TEST_PASSWORD', ''))
                page.wait_for_timeout(500)

            # Step 3: Drag the slider (may fail — tianxuan detection is brittle)
            if not self._drag_slider(page):
                logger.warning(
                    "[LoginManager] Slider verification auto-failed. "
                    "If running interactively, complete the slider by hand. "
                    "Otherwise use scripts/crawl_full.py for headful login."
                )
                # Don't raise — the user may have already solved it manually
                # if this is running in a visible browser

            # Step 4: Click login
            logger.info("[LoginManager] Clicking login button")
            page.locator('button:has-text("登录")').click()
            page.wait_for_timeout(8000)

            # Step 5: Verify we're logged in
            current_url = page.url
            logger.info(f"[LoginManager] Post-login URL: {current_url}")

            if '/auth/login' in current_url or '/auth/qrcode-login' in current_url:
                # Check for error messages
                errors = page.evaluate('''() => {
                    const msgs = document.querySelectorAll(
                        '.ant-message-notice-content, [class*="error"], [class*="toast"]'
                    );
                    return Array.from(msgs).map(e => e.textContent?.trim());
                }''')
                raise RuntimeError(f"Login failed, still on login page. Errors: {errors}")

            logger.info("[LoginManager] Login successful!")

            # Step 6: Save state
            self._save_state(browser)

        except Exception:
            logger.exception("[LoginManager] Login flow failed")
            raise
        finally:
            page.close()
            try:
                context.close()
            except Exception:
                pass

    def _drag_slider(self, page) -> bool:
        """Drag the slider captcha to the end. Returns True if verified."""
        handle = page.locator('[name="captcha-action"]')
        slider = page.locator('#v-5-form-item')

        try:
            handle.wait_for(state='visible', timeout=5000)
        except Exception:
            logger.warning("[LoginManager] Slider handle not found, may already be verified")
            text = page.evaluate(
                '() => document.querySelector("#v-5-form-item")?.textContent?.trim()'
            )
            return '通过' in (text or '')

        hb = handle.bounding_box()
        sb = slider.bounding_box()
        if not hb or not sb:
            logger.error("[LoginManager] Cannot get slider bounding boxes")
            return False

        start_x = hb['x'] + hb['width'] / 2
        start_y = hb['y'] + hb['height'] / 2
        end_x = sb['x'] + sb['width'] - hb['width'] / 2

        logger.debug(f"[LoginManager] Dragging slider: ({start_x:.0f},{start_y:.0f}) → ({end_x:.0f},{start_y:.0f})")

        page.mouse.move(start_x, start_y)
        page.wait_for_timeout(300)
        page.mouse.down()
        page.wait_for_timeout(200)

        # Smooth eased drag in 30 steps
        for i in range(1, 31):
            progress = i / 30
            eased = 1 - (1 - progress) ** 2
            x = start_x + (end_x - start_x) * eased
            y = start_y + (i % 5 - 2) * 0.5
            page.mouse.move(x, y)
            page.wait_for_timeout(25)

        page.mouse.up()
        page.wait_for_timeout(2000)

        # Verify
        text = page.evaluate(
            '() => document.querySelector("#v-5-form-item")?.textContent?.trim()'
        )
        is_passing = page.evaluate(
            '() => document.querySelector("[is-passing]")?.getAttribute("is-passing")'
        )

        verified = '通过' in (text or '') and is_passing == 'true'
        logger.info(f"[LoginManager] Slider result: text='{text}', is-passing={is_passing}, verified={verified}")
        return verified

    # ── Headed (visible browser) login — for manual captcha ──

    def _get_login_path(self) -> str:
        """Return the correct login hash route for the current platform.

        - Dev environment (star-tian-xuan-**dev**): slider captcha → ``/#/auth/login``
        - Prod environment (star-tian-xuan, no -dev): QR code → ``/#/auth/qrcode-login``
        """
        if 'dev' in self.base_url:
            return '/#/auth/login'
        return '/#/auth/qrcode-login'

    def ensure_authenticated_headed(
        self, browser: Browser, timeout: int = 120
    ) -> str:
        """Open visible browser at login page, wait for user to complete login manually.

        Use this when auth_state is stale AND the browser is visible (headed mode).
        The auto-slider is unreliable on tianxuan; this method gives the user time
        to solve the captcha by hand.

        Args:
            browser: Playwright Browser instance (must be launched headless=False).
            timeout: Max seconds to wait for the user to complete login.

        Returns:
            - ``"success"`` — login detected (URL changed away from login page), auth saved
            - ``"timeout"`` — timeout reached, browser page left OPEN for caller to re-check
            - ``"error"``   — exception during login flow

        .. note::

            On ``"timeout"`` the page and context are NOT closed — the caller
            (e.g. SessionManager) can re-check the URL later or ask the user
            to confirm manually.  Only ``"success"`` closes the temporary
            page/context.
        """
        if not self.is_configured():
            return "success"  # No auth needed — not an error

        status = "error"
        platform = self._platform or 'tianxuan'
        login_path = self._get_login_path()
        logger.info(
            f"[LoginManager] Opening visible browser for manual {platform} login "
            f"(timeout: {timeout}s, path: {login_path})"
        )

        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            ignore_https_errors=True,
        )
        page = context.new_page()

        try:
            # Navigate to login page (auto-detected: dev→slider, prod→QR code)
            login_url = self._resolve_url(login_path)
            logger.info(f"[LoginManager] Navigating to {login_url}")
            page.goto(login_url, wait_until='load', timeout=30000)
            page.wait_for_timeout(3000)

            # Pre-fill credentials if not auto-filled (only for slider login, not QR)
            if login_path == '/#/auth/login':
                form_data = page.evaluate('''() => {
                    const inputs = document.querySelectorAll('input');
                    const data = {};
                    inputs.forEach(i => { if (i.name) data[i.name] = i.value; });
                    return data;
                }''')

                if not form_data.get('username') or not form_data.get('password'):
                    logger.info("[LoginManager] Pre-filling credentials")
                    try:
                        page.locator('input[placeholder*="用户名"]').fill(os.getenv('TEST_USERNAME', ''))
                        page.locator('input[placeholder*="密码"]').fill(os.getenv('TEST_PASSWORD', ''))
                    except Exception:
                        pass  # Best-effort; user can type manually

            # Wait for user to complete slider + click login
            action_text = "Complete the slider captcha and click 登录" if login_path == '/#/auth/login' else "Scan the QR code to log in"
            logger.info(
                f"[LoginManager] ⏳ Waiting for manual login (up to {timeout}s)... "
                f"{action_text} in the browser window."
            )

            deadline = time.time() + timeout
            last_url = page.url
            while time.time() < deadline:
                current_url = page.url
                if current_url != last_url:
                    logger.debug(f"[LoginManager] URL changed: {current_url}")
                    last_url = current_url

                # Login success: URL no longer on any auth page
                if '/auth/login' not in current_url and '/auth/qrcode-login' not in current_url:
                    logger.info("[LoginManager] ✅ Manual login detected — success!")
                    self._save_state(browser)
                    status = "success"
                    return "success"

                time.sleep(1)

            # Timeout — user didn't complete login (or URL change not detected)
            logger.warning(
                f"[LoginManager] ⏰ Manual login timed out after {timeout}s — "
                f"still on login page. Browser stays open for caller to re-check."
            )
            status = "timeout"
            return "timeout"

        except Exception:
            logger.exception("[LoginManager] Manual login flow failed")
            status = "error"
            return "error"
        finally:
            # Only clean up on success or error — on timeout, keep open for re-check
            if status in ("success", "error"):
                try:
                    page.close()
                except Exception:
                    pass
                try:
                    context.close()
                except Exception:
                    pass

    def _resolve_url(self, path: str) -> str:
        """Resolve a path or hash route against the base_url."""
        if path.startswith(('http://', 'https://')):
            return path
        # Strip fragment from base_url before appending path
        base = self.base_url.split('#')[0].rstrip('/')
        return f"{base}{path}"
