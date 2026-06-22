"""Web platform adapter — wraps SessionManager for Playwright automation."""
from __future__ import annotations
import sys
import asyncio
from src.adapters.base_adapter import BaseAdapter


class WebAdapter(BaseAdapter):
    """Web adapter using existing SessionManager for browser lifecycle."""

    def __init__(self):
        self._session_manager = None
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

        from src.drivers.session_manager import SessionManager

        self._session_manager = SessionManager()
        self._session_manager.start()

        # Get a new page from session manager
        self._page = self._session_manager.new_page()

        # Navigate to target
        self._page.goto(target, wait_until="load", timeout=30000)
        self._page.wait_for_timeout(2000)  # Wait for SPA render

        return True

    def screenshot(self) -> bytes:
        """Capture current page screenshot."""
        if not self._page:
            raise RuntimeError("Not connected")
        return self._page.screenshot(type="png")

    def act(self, action: str, target: str, value: str = "") -> bool:
        """Execute action on page.

        Args:
            action: tap / input / scroll / back
            target: Element selector or description
            value: Input value (for input action)
        """
        if not self._page:
            raise RuntimeError("Not connected")

        try:
            if action == "tap":
                self._page.click(target, timeout=5000)
                return True
            elif action == "input":
                self._page.fill(target, value, timeout=5000)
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
            print(f"[WebAdapter] Action failed: {e}")
            return False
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
        """Disconnect and close page via SessionManager."""
        if self._page and self._session_manager:
            self._session_manager.close_page(self._page)
        self._page = None
        self._session_manager = None

    def get_page_objects(self, url: str):
        """Retrieve page objects for a given URL.

        Args:
            url: The URL to analyze

        Returns:
            List of page objects (empty for now — to be implemented later)
        """
        return []

    def execute_action(self, action: dict):
        """Execute a test action on the target platform.

        Args:
            action: Dict with keys like 'action', 'target', 'value'

        Returns:
            bool: True if action succeeded
        """
        action_type = action.get("action", "")
        target = action.get("target", "")
        value = action.get("value", "")
        return self.act(action_type, target, value)

    def take_screenshot(self) -> bytes:
        """Capture current screen state.

        Returns:
            PNG screenshot bytes
        """
        return self.screenshot()
