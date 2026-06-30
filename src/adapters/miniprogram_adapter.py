"""MiniProgram adapter — adb + VL vision for WeChat/Alipay MiniProgram testing."""
from __future__ import annotations
import subprocess
from src.adapters.base_adapter import BaseAdapter


class MiniProgramAdapter(BaseAdapter):
    """小程序适配器，使用 adb + VL 视觉模型进行自动化测试。"""

    # WeChat
    WX_SCHEME = "weixin://dl/business/?t="
    WX_PACKAGE = "com.tencent.mm"

    # Alipay
    ALI_SCHEME = "alipays://platformapi/startapp?appId="
    ALI_PACKAGE = "com.eg.android.AlipayGphone"

    def __init__(self):
        self._device_id: str | None = None
        self._connected: bool = False
        self._app_id: str = ""
        self._page_path: str = ""
        self._mp_platform: str = "wechat"  # wechat or alipay

    @property
    def platform(self) -> str:
        return "miniprogram"

    def connect(self, target: str, **kwargs) -> bool:
        """Connect to Android device and prepare for MiniProgram.

        Args:
            target: AppID of the MiniProgram (e.g. 'wx1234567890abcdef')
            **kwargs:
                device_id (str): specific device, default 'auto'
                page_path (str): initial page path to open
                platform (str): 'wechat' or 'alipay', default 'wechat'
        """
        device_id = kwargs.get("device_id", "auto")
        self._app_id = target
        self._page_path = kwargs.get("page_path", "")
        self._mp_platform = kwargs.get("platform", "wechat")

        result = subprocess.run(
            ["adb", "devices", "-l"],
            capture_output=True, text=True, timeout=10,
        )
        devices = []
        for line in result.stdout.split("\n")[1:]:
            # Match lines like "a6603b59   device product:ishtar model:2304FPN6DC ..."
            if "device" in line and ("product:" in line or "model:" in line or "transport_id:" in line):
                parts = line.split()
                if parts and parts[1] == "device":
                    devices.append(parts[0])

        if not devices:
            raise RuntimeError("No Android devices connected")

        self._device_id = devices[0] if device_id == "auto" else device_id
        self._connected = True
        return True

    def screenshot(self) -> bytes:
        """Capture device screenshot via adb."""
        self._ensure_connected()
        result = subprocess.run(
            ["adb", "-s", self._device_id, "exec-out", "screencap", "-p"],
            capture_output=True, timeout=10,
        )
        return result.stdout

    def act(self, action: str, target: str, value: str = "") -> bool:
        """Execute action on device.

        Actions: tap, input, scroll, back, home, open_miniprogram
        """
        self._ensure_connected()

        try:
            if action == "tap":
                if "," in target:
                    x, y = target.split(",")
                    subprocess.run(
                        ["adb", "-s", self._device_id, "shell", "input", "tap", x.strip(), y.strip()],
                        timeout=5,
                    )
                return True
            elif action == "input":
                subprocess.run(
                    ["adb", "-s", self._device_id, "shell", "input", "text", value],
                    timeout=5,
                )
                return True
            elif action == "scroll":
                subprocess.run(
                    ["adb", "-s", self._device_id, "shell", "input", "swipe", "500", "1500", "500", "500", "300"],
                    timeout=5,
                )
                return True
            elif action == "back":
                subprocess.run(
                    ["adb", "-s", self._device_id, "shell", "input", "keyevent", "4"],
                    timeout=5,
                )
                return True
            elif action == "home":
                subprocess.run(
                    ["adb", "-s", self._device_id, "shell", "input", "keyevent", "3"],
                    timeout=5,
                )
                return True
            elif action == "open_miniprogram":
                return self._open_miniprogram(target, value)
        except Exception as e:
            print(f"[MiniProgramAdapter] Action failed: {e}")
            return False
        return False

    def get_page_info(self) -> dict:
        """Return current page metadata."""
        self._ensure_connected()
        result = subprocess.run(
            ["adb", "-s", self._device_id, "shell", "dumpsys", "activity", "activities"],
            capture_output=True, text=True, timeout=10,
        )
        current_activity = ""
        for line in result.stdout.split("\n"):
            if "mResumedActivity" in line:
                current_activity = line.strip()
                break
        return {
            "title": current_activity,
            "url": self._page_path,
            "platform": "miniprogram",
            "app_id": self._app_id,
            "device_id": self._device_id,
        }

    def wait_for_stable(self, timeout_ms: int = 3000):
        """Wait for page to stabilize after action."""
        import time
        time.sleep(timeout_ms / 1000)

    def disconnect(self):
        """Disconnect and release resources."""
        self._connected = False
        self._device_id = None
        self._app_id = ""
        self._page_path = ""

    def _open_miniprogram(self, app_id: str, page_path: str = "") -> bool:
        """Open a MiniProgram via WeChat scheme.

        Uses `weixin://dl/business/?t=<appId>` to launch the MiniProgram.
        Falls back to opening WeChat directly if scheme fails.
        """
        target_app_id = app_id or self._app_id
        if not target_app_id:
            print("[MiniProgramAdapter] No AppID provided")
            return False

        scheme_url = f"{self.WX_SCHEME}{target_app_id}"
        try:
            result = subprocess.run(
                ["adb", "-s", self._device_id, "shell", "am", "start", "-a", "android.intent.action.VIEW", "-d", scheme_url],
                timeout=10,
            )
            if page_path:
                self._page_path = page_path
            return result.returncode == 0
        except Exception as e:
            print(f"[MiniProgramAdapter] Failed to open MiniProgram: {e}")
            return False

    def _ensure_connected(self):
        if not self._connected:
            raise RuntimeError("Not connected. Call connect() first.")
