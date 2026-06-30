"""HarmonyOS platform adapter — wraps adb for HarmonyOS device automation."""
from __future__ import annotations
import subprocess
from src.adapters.base_adapter import BaseAdapter


class HarmonyAdapter(BaseAdapter):
    """HarmonyOS adapter using adb for device automation."""

    def __init__(self):
        self._device_id = None
        self._connected = False
        self._bundle_id = ""

    @property
    def platform(self) -> str:
        return "harmony"

    def connect(self, target: str, **kwargs) -> bool:
        """Connect to HarmonyOS device.

        Args:
            target: Device ID or 'auto' for first connected device
            **kwargs: bundle_id (str) - HarmonyOS bundle ID
        """
        self._bundle_id = kwargs.get("bundle_id", "")

        result = subprocess.run(
            ['adb', 'devices', '-l'],
            capture_output=True, text=True, timeout=10
        )

        devices = []
        for line in result.stdout.split('\n')[1:]:
            if 'device' in line and ('product:' in line or 'model:' in line or 'transport_id:' in line):
                parts = line.split()
                if parts and parts[1] == 'device':
                    devices.append(parts[0])

        if not devices:
            raise RuntimeError("No Android devices connected")

        if target == 'auto' or not target:
            self._device_id = devices[0]
        else:
            self._device_id = target

        self._connected = True
        return True

    def screenshot(self) -> bytes:
        """Capture device screenshot via adb."""
        if not self._connected:
            raise RuntimeError("Not connected")

        result = subprocess.run(
            ['adb', '-s', self._device_id, 'exec-out', 'screencap', '-p'],
            capture_output=True, timeout=10
        )
        return result.stdout

    def act(self, action: str, target: str, value: str = "") -> bool:
        """Execute action on device.

        Args:
            action: tap / input / scroll / back / home / launch
            target: Element description or coordinates
            value: Input value (for input action) or bundle_id (for launch)
        """
        if not self._connected:
            raise RuntimeError("Not connected")

        try:
            if action == "tap":
                if ',' in target:
                    x, y = target.split(',')
                    subprocess.run(
                        ['adb', '-s', self._device_id, 'shell', 'input', 'tap', x.strip(), y.strip()],
                        timeout=5
                    )
                else:
                    print(f"[HarmonyAdapter] VL tap: {target}")
                return True
            elif action == "input":
                subprocess.run(
                    ['adb', '-s', self._device_id, 'shell', 'input', 'text', value],
                    timeout=5
                )
                return True
            elif action == "scroll":
                subprocess.run(
                    ['adb', '-s', self._device_id, 'shell', 'input', 'swipe', '500', '1500', '500', '500', '300'],
                    timeout=5
                )
                return True
            elif action == "back":
                subprocess.run(
                    ['adb', '-s', self._device_id, 'shell', 'input', 'keyevent', '4'],
                    timeout=5
                )
                return True
            elif action == "home":
                subprocess.run(
                    ['adb', '-s', self._device_id, 'shell', 'input', 'keyevent', '3'],
                    timeout=5
                )
                return True
            elif action == "launch":
                bundle_id = value or self._bundle_id
                if bundle_id:
                    subprocess.run(
                        ['adb', '-s', self._device_id, 'shell', 'am', 'start', '-n', f'{bundle_id}/.MainAbility'],
                        timeout=10
                    )
                return True
        except Exception as e:
            print(f"[HarmonyAdapter] Action failed: {e}")
            return False
        return False

    def get_page_info(self) -> dict:
        """Get current app information."""
        if not self._connected:
            return {"title": "", "url": "", "platform": "harmony"}

        result = subprocess.run(
            ['adb', '-s', self._device_id, 'shell', 'dumpsys', 'activity', 'activities'],
            capture_output=True, text=True, timeout=10
        )

        current_activity = ""
        for line in result.stdout.split('\n'):
            if 'mResumedActivity' in line:
                current_activity = line.strip()
                break

        return {
            "title": current_activity,
            "url": "",
            "platform": "harmony",
            "device_id": self._device_id,
            "bundle_id": self._bundle_id,
        }

    def wait_for_stable(self, timeout_ms: int = 3000):
        """Wait for device to stabilize."""
        import time
        time.sleep(timeout_ms / 1000)

    def disconnect(self):
        """Disconnect from device."""
        self._connected = False
        self._device_id = None
        self._bundle_id = ""
