"""Web platform adapter — wraps SessionManager for Playwright automation."""
from __future__ import annotations
import os
import sys
import asyncio
import time
from src.adapters.base_adapter import BaseAdapter


class WebAdapter(BaseAdapter):
    """Web adapter using existing SessionManager for browser lifecycle."""

    # TianXuan platform domains that require auto-login
    TIANXUAN_DOMAINS = ["app.example.com"]

    def __init__(self):
        self._session_manager = None
        self._session = None
        self._page = None

    @property
    def platform(self) -> str:
        return "web"

    def connect(self, target: str, **kwargs) -> bool:
        """Connect to web page using SessionManager.

        Args:
            target: URL to open
            **kwargs: headless (bool), viewport (dict)
        """
        # Ensure ProactorEventLoop on Windows (CLAUDE.md #13)
        if sys.platform == 'win32':
            if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
                asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

        from src.drivers.session_manager import SessionManager, ExecutionSession

        self._session_manager = SessionManager()
        self._session_manager.start()

        # Create ExecutionSession using CDP endpoint
        cdp_endpoint = self._session_manager.cdp_endpoint
        if not cdp_endpoint:
            raise RuntimeError("SessionManager CDP endpoint not available")
        
        self._session = ExecutionSession(cdp_endpoint)
        self._page = self._session.new_page()
        
        # Set viewport to fullscreen
        self._page.set_viewport_size({"width": 1920, "height": 1080})

        # Navigate to target
        self._page.goto(target, wait_until="load", timeout=30000)
        self._page.wait_for_timeout(2000)  # Wait for SPA render

        # Auto-login for TianXuan platform (may redirect to login page)
        self._handle_tianxuan_login(target)

        # After login, navigate back to target URL if needed
        current_url = self._page.url
        if target not in current_url and "/auth/login" not in current_url:
            print(f"[WebAdapter] Navigating back to target: {target}")
            self._page.goto(target, wait_until="load", timeout=30000)
            self._page.wait_for_timeout(2000)

        return True

    def _handle_tianxuan_login(self, target: str):
        """Handle auto-login for TianXuan platform."""
        current_url = self._page.url
        
        # Check if we're on a TianXuan domain
        is_tianxuan = any(domain in current_url for domain in self.TIANXUAN_DOMAINS)
        if not is_tianxuan:
            return
        
        # Check if redirected to login page
        if "/auth/qrcode-login" in current_url:
            # Switch to slider login page
            base_url = target.split("#")[0]
            login_url = base_url + "#/auth/login"
            print(f"[WebAdapter] Detected QR login page, switching to slider login: {login_url}")
            self._page.goto(login_url, wait_until="load", timeout=15000)
            self._page.wait_for_timeout(2000)
            current_url = self._page.url
        
        if "/auth/login" in current_url:
            print("[WebAdapter] Detected login page, performing auto-login...")
            self._do_tianxuan_login()
    
    def _do_tianxuan_login(self):
        """Perform auto-login with credentials from environment variables."""
        try:
            # Wait for login form to load
            self._page.wait_for_timeout(1000)
            
            # Fill username (should already be pre-filled with admin)
            username_input = self._page.locator('input[placeholder*="用户名"], input[name="username"], input[type="text"]').first
            if username_input.is_visible():
                username_input.fill(os.getenv("TEST_USERNAME", ""))
            
            # Fill password
            password_input = self._page.locator('input[placeholder*="密码"], input[name="password"], input[type="password"]').first
            if password_input.is_visible():
                password_input.fill(os.getenv("TEST_PASSWORD", ""))
            
            # Handle slider captcha
            slider = self._page.locator('[name="captcha-action"]').first
            if slider.is_visible():
                slider_box = slider.bounding_box()
                if slider_box:
                    # The track is the captcha container (parent of slider)
                    track = self._page.locator('[name="captcha"], [id*="captcha"]').first
                    if not track.is_visible():
                        track = self._page.locator('[class*="track"]').first
                    if track.is_visible():
                        track_box = track.bounding_box()
                        if track_box:
                            # Ensure track and slider are on same Y axis
                            if abs(track_box['y'] - slider_box['y']) < 60:
                                start_x = slider_box['x'] + slider_box['width'] / 2
                                start_y = slider_box['y'] + slider_box['height'] / 2
                                end_x = track_box['x'] + track_box['width'] - slider_box['width'] / 2 - 2

                                self._page.mouse.move(start_x, start_y)
                                self._page.wait_for_timeout(300)
                                self._page.mouse.down()
                                self._page.wait_for_timeout(150)
                                steps = 30
                                for i in range(steps):
                                    progress = (i + 1) / steps
                                    # Ease-in-out curve
                                    eased = progress * progress * (3 - 2 * progress)
                                    cur_x = start_x + (end_x - start_x) * eased
                                    self._page.mouse.move(cur_x, start_y)
                                    self._page.wait_for_timeout(15 + (i % 5) * 8)
                                self._page.mouse.up()
                                self._page.wait_for_timeout(2500)
                            else:
                                print(f"[WebAdapter] Track/slider Y mismatch: track={track_box['y']:.0f} slider={slider_box['y']:.0f}")
            
            # Click login button
            login_btn = self._page.locator('button:has-text("登录"), button[type="submit"]').first
            if login_btn.is_visible():
                login_btn.click()
                self._page.wait_for_timeout(3000)
                
                # Check if login succeeded
                if "/auth/login" not in self._page.url:
                    print("[WebAdapter] Login successful")
                else:
                    print("[WebAdapter] Login may have failed, continuing...")
            
        except Exception as e:
            print(f"[WebAdapter] Login error: {e}")

    def screenshot(self) -> bytes:
        """Capture current page screenshot."""
        if not self._page:
            raise RuntimeError("Not connected")
        return self._page.screenshot(type="png")

    def act(self, action: str, target: str, value: str = "") -> bool:
        """Execute action on page.

        Args:
            action: tap / input / scroll / back
            target: CSS selector or natural language element description
            value: Input value (for input action)
        """
        if not self._page:
            raise RuntimeError("Not connected")

        try:
            if action == "tap":
                resolved = self._resolve_element(target)
                resolved.click(timeout=5000)
                return True
            elif action == "input":
                resolved = self._resolve_element(target)
                # Check if element is actually fillable
                tag = resolved.evaluate("el => el.tagName.toLowerCase()")
                if tag in ("input", "textarea", "select"):
                    resolved.fill(value, timeout=5000)
                    return True
                else:
                    # Not an input element, fall back to tap
                    resolved.click(timeout=5000)
                    return True
            elif action == "scroll":
                direction = value or "down"
                delta = 300 if direction == "down" else -300
                self._page.mouse.wheel(0, delta)
                return True
            elif action == "back":
                self._page.go_back()
                return True
        except Exception as e:
            print(f"[WebAdapter] Action failed ({action} → {target}): {e}")
            return False
        return False

    def _resolve_element(self, target: str):
        """Resolve target to Playwright Locator.

        Strategy: CSS selector -> getByText -> getByRole -> getByLabel ->
                  getByPlaceholder -> smart keyword search.
        """
        if not self._page:
            raise RuntimeError("Not connected")

        # 1. If it looks like a CSS selector, use directly
        if any(c in target for c in ['[', '.', '#', '>', '=']) and '(' not in target:
            loc = self._page.locator(target).first
            if loc.is_visible(timeout=1000):
                return loc

        # 2. getByText (exact + substring)
        try:
            loc = self._page.get_by_text(target, exact=True).first
            if loc.is_visible(timeout=500):
                return loc
        except Exception:
            pass
        try:
            loc = self._page.get_by_text(target, exact=False).first
            if loc.is_visible(timeout=500):
                return loc
        except Exception:
            pass

        # 3. Smart keyword extraction: "search_box" -> ["search"], "search button" -> ["search", "button"]
        keywords = self._extract_keywords(target)

        # 4. Try getByRole for extracted keywords
        role_map = {
            "button": "button", "link": "link", "input": "textbox",
            "search": "search", "dropdown": "combobox", "combobox": "combobox",
            "tab": "tab", "menu": "menu", "dialog": "dialog",
        }
        for kw in keywords:
            if kw in role_map:
                try:
                    loc = self._page.get_by_role(role_map[kw]).first
                    if loc.is_visible(timeout=500):
                        return loc
                except Exception:
                    pass

        # 5. Try getByLabel / getByPlaceholder for each keyword
        for kw in keywords:
            for finder in [self._page.get_by_label, self._page.get_by_placeholder]:
                try:
                    loc = finder(kw).first
                    if loc.is_visible(timeout=500):
                        return loc
                except Exception:
                    pass

        # 6. Smart DOM search: find visible elements whose text/aria matches any keyword
        best = self._smart_find_by_keywords(keywords)
        if best:
            return best

        # 7. Fallback: try as raw CSS selector
        return self._page.locator(target).first

    def _extract_keywords(self, target: str) -> list[str]:
        """Extract meaningful keywords from VL description."""
        import re
        # Split on common separators and non-alphanumeric
        words = re.split(r'[_\-/,.\s]+', target.lower())
        # Filter stop words
        stop = {'the', 'a', 'an', 'to', 'of', 'on', 'in', 'at', 'by', 'and', 'or', 'is', 'be', 'it', 'do'}
        keywords = [w for w in words if w and w not in stop and len(w) > 1]
        return keywords if keywords else [target.lower()]

    def _smart_find_by_keywords(self, keywords: list):
        """Search visible DOM elements for text/aria matching keywords."""
        if not self._page:
            return None

        try:
            # Get all visible interactive elements via JS
            elements = self._page.evaluate("""() => {
                const results = [];
                const interactiveTags = ['input', 'textarea', 'button', 'a', 'select', 'label'];
                const interactiveRoles = ['button', 'link', 'textbox', 'search', 'combobox', 'tab', 'menuitem', 'option'];

                for (const el of document.querySelectorAll('*')) {
                    const tag = el.tagName.toLowerCase();
                    const role = el.getAttribute('role') || '';
                    const isInteractive = interactiveTags.includes(tag) || interactiveRoles.includes(role);
                    if (!isInteractive) continue;

                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) continue;
                    const style = getComputedStyle(el);
                    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') continue;

                    const aria = el.getAttribute('aria-label') || '';
                    const placeholder = el.getAttribute('placeholder') || '';
                    const title = el.getAttribute('title') || '';
                    const name = el.getAttribute('name') || '';
                    const type = el.getAttribute('type') || '';
                    const id = el.id || '';
                    const text = (el.textContent || '').trim().substring(0, 80);

                    // Skip very long text (likely container, not label)
                    if (text.length > 60 && !aria && !placeholder) continue;

                    results.push({
                        tag, id, aria, placeholder, title, name, type, role, text,
                        x: rect.x + rect.width / 2,
                        y: rect.y + rect.height / 2,
                        w: rect.width, h: rect.height,
                    });
                }
                return results;
            }""")

            best_score = 0
            best_el = None
            for el in elements:
                score = 0
                # Build searchable from attributes (not text content)
                searchable = f"{el.get('aria', '')} {el.get('placeholder', '')} {el.get('title', '')} {el.get('name', '')} {el.get('id', '')} {el.get('text', '')}".lower()
                for kw in keywords:
                    if kw in searchable:
                        score += 10
                    # Partial match
                    for word in searchable.split():
                        if len(kw) > 2 and (kw in word or word in kw):
                            score += 3
                # Bonus for interactive elements
                if el['tag'] in ('input', 'textarea', 'button', 'a', 'select'):
                    score += 5
                # Bonus for having placeholder/aria (more likely to be a labeled control)
                if el['placeholder'] or el['aria']:
                    score += 3
                if score > best_score:
                    best_score = score
                    best_el = el

            if best_el and best_score >= 8:
                # Build locator from best matching attribute
                if best_el['id']:
                    return self._page.locator(f'#{best_el["id"]}').first
                if best_el['aria']:
                    return self._page.get_by_role(best_el['tag'], name=best_el['aria']).first if best_el.get('role') else self._page.locator(f'[aria-label="{best_el["aria"]}"]').first
                if best_el['placeholder']:
                    return self._page.get_by_placeholder(best_el['placeholder']).first
                if best_el['name']:
                    return self._page.locator(f'[name="{best_el["name"]}"]').first
                if best_el['title']:
                    return self._page.locator(f'[title="{best_el["title"]}"]').first
                # Last resort: use short text content (button/link labels)
                if best_el['text'] and len(best_el['text']) < 30:
                    return self._page.get_by_text(best_el['text'], exact=True).first
        except Exception as e:
            print(f"[WebAdapter] Smart find error: {e}")

        return None
        return False

    def get_page_info(self) -> dict:
        """Get current page information."""
        if not self._page:
            return {"title": "", "url": "", "platform": "web"}
        return {
            "title": self._page.title(),
            "url": self._page.url,
            "platform": "web",
        }

    def wait_for_stable(self, timeout_ms: int = 3000):
        """Wait for page to stabilize."""
        if self._page:
            self._page.wait_for_timeout(timeout_ms)

    def disconnect(self):
        """Disconnect and close page via ExecutionSession."""
        if self._page and self._session:
            try:
                self._session.close_page(self._page)
            except Exception:
                pass
        self._page = None
        self._session = None
        if self._session_manager:
            try:
                self._session_manager.stop()
            except Exception:
                pass
            # Force stop Playwright keepalive if stop() didn't clean it
            if self._session_manager._pw_keepalive:
                try:
                    self._session_manager._pw_keepalive.stop()
                except Exception:
                    pass
                self._session_manager._pw_keepalive = None
        self._session_manager = None


