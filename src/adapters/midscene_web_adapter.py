"""MidsceneWebAdapter — Web adapter backed by MidsceneBridge (Node.js subprocess)."""
from __future__ import annotations
import base64
from src.adapters.base_adapter import BaseAdapter


class MidsceneWebAdapter(BaseAdapter):
    """Web adapter using MidsceneBridge for AI-driven visual automation.

    Bridge manages its own Playwright browser. Python communicates via HTTP.
    """

    def __init__(self):
        self._bridge = None
        self._target_url = ""

    @property
    def platform(self) -> str:
        return "web"

    def connect(self, target: str, **kwargs) -> bool:
        self._target_url = target
        self._username = kwargs.get('username', '')
        self._password = kwargs.get('password', '')
        from src.drivers.midscene_bridge import MidsceneBridge
        from src.utils.config import get_midscene_config

        mc = get_midscene_config()
        self._bridge = MidsceneBridge(port=9900, model_config=mc)
        self._bridge.start()
        self._bridge.launch(
            headless=kwargs.get('headless', True),
            viewport={'width': 1920, 'height': 1080},
        )

        # Navigate to target (may redirect to login)
        self._bridge.navigate(target)
        self._handle_login()

        # After login, we may be on home page. Navigate to target via SPA.
        # Extract the hash route path for the target
        info = self._bridge.get_page_info()
        current_url = info.get("url", "")
        if self._target_url not in current_url:
            # Try direct navigation again
            self._bridge.navigate(self._target_url)
            import time
            time.sleep(3)
            # If still not on target, use act() to navigate via sidebar
            info = self._bridge.get_page_info()
            if self._target_url not in info.get("url", ""):
                # Extract readable name from URL path for act()
                path = self._target_url.split("#/")[-1] if "#" in self._target_url else ""
                if path:
                    section = path.split("/")[-1].replace("list", "列表").replace("detail", "详情")
                    try:
                        self._bridge.act(f"在左侧菜单中找到并点击包含'{section}'的菜单项")
                        import time
                        time.sleep(3)
                    except Exception:
                        pass

        return True

    def _handle_login(self):
        """Handle auto-login with provided credentials."""
        import time as _time
        info = self._bridge.get_page_info()
        url = info.get("url", "")

        # Already logged in?
        if "auth" not in url and "login" not in url:
            return

        # Determine credentials: use provided or fallback to defaults
        username = self._username or "admin"
        password = self._password or "admin"

        # If URL has hash route (SPA), navigate to login page
        if "#" in self._target_url:
            base = self._target_url.split("#")[0]
            try:
                self._bridge.navigate(base + "#/auth/login")
                _time.sleep(3)
            except Exception:
                pass

        # Fill credentials using AI
        try:
            self._bridge.act(f"在用户名输入框中输入'{username}'")
            _time.sleep(1)
            self._bridge.act(f"在密码输入框中输入'{password}'")
            _time.sleep(1)
        except Exception as e:
            print(f"[MidsceneWebAdapter] Fill credentials error: {e}")

        # Slider: only for TianXuan (has slider captcha)
        target_host = self._target_url.split("//")[-1].split("/")[0].split("#")[0]
        is_tianxuan = "star-tian-xuan" in target_host
        if is_tianxuan:
            try:
                self._bridge.slider_drag()
                _time.sleep(1)
            except Exception as e:
                print(f"[MidsceneWebAdapter] Slider drag error: {e}")

        # Click login button
        try:
            self._bridge.act("点击页面上的登录按钮")
            _time.sleep(3)
        except Exception as e:
            print(f"[MidsceneWebAdapter] Click login error: {e}")
            # Fallback: try tapping the button directly
            try:
                self._bridge.tap("登录")
                _time.sleep(3)
            except Exception:
                pass

        # Navigate to target if still not there
        info = self._bridge.get_page_info()
        current_url = info.get("url", "")
        if self._target_url.split("#")[0] not in current_url:
            try:
                self._bridge.navigate(self._target_url)
                _time.sleep(3)
            except Exception:
                pass

    def act_instant(self, action_type: str, target: str, value: str = "") -> dict:
        if action_type == "tap":
            return self._bridge.tap(target)
        elif action_type == "input":
            return self._bridge.input(target, value)
        elif action_type == "scroll":
            scroll_map = {"down": "scrollToBottom", "up": "scrollToTop",
                          "left": "scrollToLeft", "right": "scrollToRight"}
            scroll_type = scroll_map.get(value, "scrollToBottom")
            return self._bridge.scroll(target, scroll_type=scroll_type)
        elif action_type == "back":
            return self._bridge.go_back()
        return {"error": f"Unknown action: {action_type}"}

    def act_planning(self, prompt: str) -> dict:
        """Auto Planning with retry and error recovery."""
        # Attempt 1: original instruction
        try:
            return self._bridge.act(prompt)
        except Exception as e:
            err_msg = str(e).lower()
            not_found = any(k in str(e) for k in ["未找到", "没找到", "找不到", "not found", "Failed to continue", "Task failed"])

            # Scroll fallback
            if any(k in prompt.lower() for k in ["scroll", "滚动", "翻页"]):
                try:
                    self._bridge.scroll("", scroll_type="scrollToBottom")
                    return {"ok": True, "fallback": "scroll"}
                except Exception:
                    pass

            # Attempt 2: rephrase as a simpler, more generic instruction
            if not_found:
                simplified = self._simplify_instruction(prompt)
                if simplified != prompt:
                    try:
                        return self._bridge.act(simplified)
                    except Exception:
                        pass

            # Navigation fallback: go back
            if any(k in prompt.lower() for k in ["后退", "返回", "back"]) or not_found:
                try:
                    self._bridge.go_back()
                    return {"ok": True, "fallback": "back"}
                except Exception:
                    pass

            # Last resort: scroll
            if not_found:
                try:
                    self._bridge.scroll("", scroll_type="scrollToBottom")
                    return {"ok": True, "fallback": "scroll"}
                except Exception:
                    pass
            raise

    @staticmethod
    def _simplify_instruction(prompt: str) -> str:
        """Rephrase a failed instruction into a simpler, more generic one."""
        import re
        # Remove specific element names, keep action intent
        simplified = re.sub(r"['\u2018\u2019].*?['\u2018\u2019]", "", prompt)
        simplified = re.sub(r"「.*?」", "", simplified)
        simplified = simplified.strip()

        # If too short after cleaning, use a generic version
        if len(simplified) < 10:
            if any(k in prompt for k in ["查看", "详情", "编辑"]):
                return "点击页面上第一个可操作的按钮或链接。"
            if any(k in prompt for k in ["填写", "输入", "表单"]):
                return "在页面的第一个输入框中填入测试数据。"
            return "点击页面上最显眼的可交互元素。"

        # Add fallback prefix
        return f"尝试以下操作：{simplified}。如果找不到精确目标，点击页面上最接近的元素。"

    def query_page(self, question: str):
        return self._bridge.query(question)

    def assert_page(self, condition: str) -> dict:
        return self._bridge.assert_(condition)

    def navigate(self, url: str) -> dict:
        """Direct page navigation (for rollback)."""
        return self._bridge.navigate(url)

    def screenshot(self) -> bytes:
        resp = self._bridge.screenshot()
        return base64.b64decode(resp.get('base64', ''))

    def act(self, action: str, target: str, value: str = "") -> bool:
        if not self._bridge:
            return False
        result = self.act_instant(action, target, value)
        return not result.get("error")

    def get_page_info(self) -> dict:
        try:
            return self._bridge.get_page_info()
        except Exception:
            return {"url": self._target_url, "title": ""}

    def wait_for_stable(self, timeout_ms: int = 3000):
        if self._bridge:
            import time
            time.sleep(timeout_ms / 1000)

    def disconnect(self):
        if self._bridge:
            self._bridge.stop()
            self._bridge = None
