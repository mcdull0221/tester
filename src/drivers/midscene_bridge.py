"""Midscene.js Bridge client for Python.

Manages a Node.js midscene_bridge subprocess that runs its own Playwright
browser with Midscene.js AI agent. Python drives all navigation + actions
through HTTP API calls.

Usage::

    from src.drivers.midscene_bridge import MidsceneBridge

    bridge = MidsceneBridge(port=9900, model_config={...})
    bridge.start()
    bridge.launch(headless=True, viewport={'width': 1920, 'height': 1080})
    bridge.navigate('https://target.com/login')
    bridge.tap('新增网点')
    bridge.stop()
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.request
import urllib.error
from pathlib import Path
from typing import Any

from loguru import logger


class MidsceneBridge:
    """Manages a Node.js Midscene bridge subprocess.

    The bridge launches its own Playwright browser and exposes Midscene
    PlaywrightAgent via HTTP. Python sends commands through this client.
    """

    def __init__(
        self,
        port: int = 9900,
        *,
        model_config: dict | None = None,
        startup_timeout: float = 60,
    ):
        self.port = port
        self.model_config = model_config or {}
        self._startup_timeout = startup_timeout
        self._process: subprocess.Popen | None = None
        self._ready = False

    @property
    def is_running(self) -> bool:
        if self._process is None:
            return False
        if self._process.poll() is not None:
            self._ready = False
            return False
        return self._ready

    # ── Lifecycle ──────────────────────────────────────────────────────────

    def start(self) -> bool:
        """Start the Node.js bridge process, handling port conflicts."""
        if self._process and self._process.poll() is None:
            return True

        # Kill any existing process on this port
        self._kill_port_occupant()

        bridge_js = Path(__file__).resolve().parent.parent.parent / 'scripts' / 'midscene_bridge.js'
        if not bridge_js.exists():
            raise FileNotFoundError(f"Bridge script not found: {bridge_js}")

        env = os.environ.copy()
        env['BRIDGE_PORT'] = str(self.port)

        mc = self.model_config
        if mc.get('model_name'):
            env['MIDSCENE_MODEL_NAME'] = mc['model_name']
        if mc.get('base_url'):
            env['MIDSCENE_MODEL_BASE_URL'] = mc['base_url']
        if mc.get('api_key'):
            env['MIDSCENE_MODEL_API_KEY'] = mc['api_key']
        if mc.get('model_family'):
            env['MIDSCENE_MODEL_FAMILY'] = mc['model_family']
        if mc.get('max_tokens'):
            env['MIDSCENE_MODEL_MAX_TOKENS'] = str(mc['max_tokens'])

        try:
            self._process = subprocess.Popen(
                ['node', str(bridge_js)],
                env=env,
                cwd=str(bridge_js.parent.parent),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
            )
            logger.info(f"[Bridge] Started node process PID={self._process.pid} on port {self.port}")

            # Consume stdout/stderr to prevent pipe buffer deadlock
            import threading
            def _drain(pipe, label):
                try:
                    for line in iter(pipe.readline, b''):
                        text = line.decode('utf-8', errors='replace').rstrip()
                        if text:
                            logger.debug(f"[Bridge {label}] {text}")
                except Exception:
                    pass
            if self._process.stdout:
                threading.Thread(target=_drain, args=(self._process.stdout, "stdout"), daemon=True).start()
            if self._process.stderr:
                threading.Thread(target=_drain, args=(self._process.stderr, "stderr"), daemon=True).start()
        except Exception as e:
            logger.error(f"[Bridge] Failed to start: {e}")
            return False

        return self._wait_for_health()

    def _kill_port_occupant(self):
        """Kill any process listening on this port (stale bridge from prior session)."""
        try:
            if os.name == 'nt':
                import subprocess as sp
                # netstat -aon | findstr :PORT
                result = sp.run(
                    ['netstat', '-aon'],
                    capture_output=True, text=True, timeout=5,
                    creationflags=sp.CREATE_NO_WINDOW,
                )
                for line in result.stdout.splitlines():
                    if f':{self.port}' in line and 'LISTENING' in line:
                        parts = line.split()
                        pid = parts[-1]
                        logger.info(f"[Bridge] Killing stale process on port {self.port} (PID {pid})")
                        sp.run(
                            ['taskkill', '/F', '/PID', pid],
                            capture_output=True, timeout=5,
                            creationflags=sp.CREATE_NO_WINDOW,
                        )
                        time.sleep(0.5)
            else:
                import subprocess as sp
                result = sp.run(
                    ['lsof', '-ti', f':{self.port}'],
                    capture_output=True, text=True, timeout=5,
                )
                for pid in result.stdout.strip().split('\n'):
                    if pid:
                        logger.info(f"[Bridge] Killing stale PID {pid} on port {self.port}")
                        sp.run(['kill', '-9', pid], capture_output=True, timeout=5)
                        time.sleep(0.5)
        except Exception as e:
            logger.debug(f"[Bridge] Port cleanup attempt: {e}")

    def stop(self):
        """Destroy everything and kill bridge process."""
        try:
            self._post('/api/destroy', {})
        except Exception:
            pass
        if self._process:
            try:
                self._process.terminate()
                self._process.wait(timeout=5)
            except Exception:
                try:
                    self._process.kill()
                except Exception:
                    pass
            self._process = None
        self._ready = False

    # ── Browser Management ─────────────────────────────────────────────────

    def launch(
        self,
        *,
        headless: bool = True,
        viewport: dict | None = None,
        base_url: str = '',
        storage_state: str | dict | None = None,
    ) -> dict:
        """Launch a new browser in the bridge process.

        Args:
            headless: Run in headless mode.
            viewport: {'width': 1920, 'height': 1080}.
            base_url: Optional URL to navigate to after launch.
            storage_state: Path to storage state JSON file, or dict with
                cookies/storageState for authentication.
        """
        body: dict[str, Any] = {
            'headless': headless,
            'viewport': viewport or {'width': 1920, 'height': 1080},
            'baseUrl': base_url,
            'modelConfig': self.model_config or None,
        }

        # Load storage state if a file path is given
        if storage_state:
            if isinstance(storage_state, str) and Path(storage_state).exists():
                with open(storage_state, 'r', encoding='utf-8') as f:
                    body['storageState'] = json.load(f)
            elif isinstance(storage_state, dict):
                body['storageState'] = storage_state

        # Retry: Bridge may still be starting after health check timeout
        last_err = None
        for attempt in range(3):
            try:
                logger.info(f"[Bridge] Launch attempt {attempt+1}...")
                result = self._post('/api/start', body, timeout=180)
                logger.info(f"[Bridge] Launch succeeded: {result.get('ok', False)}")
                return result
            except (ConnectionError, RuntimeError) as e:
                last_err = e
                logger.error(f"[Bridge] Launch attempt {attempt+1} failed: {e}")
                if attempt < 2:
                    time.sleep(5)
        raise last_err

    def navigate(self, url: str, *, timeout: int = 30000) -> dict:
        """Navigate the current page to a URL."""
        last_err = None
        for attempt in range(3):
            try:
                return self._post('/api/navigate', {'url': url, 'timeout': timeout})
            except (ConnectionError, RuntimeError) as e:
                last_err = e
                if attempt < 2:
                    logger.info(f"[Bridge] Navigate attempt {attempt+1} failed, retrying in 3s...")
                    time.sleep(3)
        raise last_err

    def go_back(self) -> dict:
        """Navigate back one page (deterministic, no AI)."""
        return self._post('/api/go-back', {})

    def get_page_info(self) -> dict:
        """Get current page URL and title (deterministic, no AI)."""
        return self._post('/api/page-info', {})

    def slider_drag(self, selector: str = '', track_selector: str = '') -> dict:
        """Drag slider captcha to right end via Playwright DOM (deterministic)."""
        body = {}
        if selector:
            body['selector'] = selector
        if track_selector:
            body['trackSelector'] = track_selector
        return self._post('/api/slider-drag', body)

    # ── AI Actions ─────────────────────────────────────────────────────────

    def tap(self, target: str) -> dict:
        """Click an element described in natural language."""
        return self._post('/api/action', {'actionType': 'tap', 'target': target})

    def input(self, target: str, value: str) -> dict:
        """Type text into an element."""
        return self._post('/api/action', {'actionType': 'input', 'target': target, 'value': value})

    def hover(self, target: str) -> dict:
        return self._post('/api/action', {'actionType': 'hover', 'target': target})

    def scroll(self, target: str = '', *, scroll_type: str = 'down') -> dict:
        return self._post('/api/action', {
            'actionType': 'scroll', 'target': target,
            'scrollParam': {'scrollType': scroll_type},
        })

    def clear_input(self, target: str) -> dict:
        return self._post('/api/action', {'actionType': 'clearInput', 'target': target})

    def keyboard_press(self, key: str) -> dict:
        return self._post('/api/action', {'actionType': 'keyboardPress', 'target': key})

    def wait_for(self, condition: str, timeout_ms: int = 10000) -> dict:
        return self._post('/api/action', {'actionType': 'waitFor', 'target': condition, 'timeoutMs': timeout_ms})

    def assert_(self, condition: str) -> dict:
        return self._post('/api/action', {'actionType': 'assert', 'target': condition})

    def act(self, prompt: str, *, deep_think: bool = False) -> dict:
        """Complex natural-language instruction with auto-planning."""
        return self._post('/api/act', {'prompt': prompt, 'deepThink': deep_think}, timeout=300)

    def query(self, prompt: str) -> Any:
        resp = self._post('/api/query', {'prompt': prompt}, timeout=300)
        return resp.get('result')

    # ── Screenshot ─────────────────────────────────────────────────────────

    def screenshot(self, filepath: str = '', *, timeout: float = 30) -> dict:
        """Take screenshot. If filepath given, saves to disk; else returns base64."""
        body = {}
        if filepath:
            body['filepath'] = filepath
        last_err = None
        for attempt in range(3):
            try:
                return self._post('/api/screenshot', body, timeout=timeout)
            except (TimeoutError, ConnectionError, RuntimeError) as e:
                last_err = e
                if attempt < 2:
                    logger.warning(f"[Bridge] Screenshot attempt {attempt+1} failed: {e}, retrying...")
                    time.sleep(1)
        raise last_err

    # ── Health ─────────────────────────────────────────────────────────────

    def health(self) -> dict:
        try:
            return self._get('/api/health')
        except Exception:
            return {'ok': False}

    def _get(self, path: str, *, timeout: float = 10) -> dict:
        """Send GET request to the bridge."""
        url = f'http://127.0.0.1:{self.port}{path}'
        req = urllib.request.Request(url, headers={'Content-Type': 'application/json'})
        try:
            resp = urllib.request.urlopen(req, timeout=timeout)
            return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body_text = e.read().decode('utf-8', errors='replace')
            try:
                return json.loads(body_text)
            except Exception:
                return {'error': body_text[:200]}
        except urllib.error.URLError:
            return {'ok': False}

    # ── Internals ──────────────────────────────────────────────────────────

    def _wait_for_health(self) -> bool:
        """Poll /api/health until the bridge is ready."""
        deadline = time.time() + self._startup_timeout
        attempt = 0
        while time.time() < deadline:
            attempt += 1
            # Check if process is still alive
            if self._process and self._process.poll() is not None:
                logger.error(f"[Bridge] Process died (exit code={self._process.returncode})")
                stderr_out = ""
                try:
                    stderr_out = self._process.stderr.read().decode('utf-8', errors='replace')[:500]
                except Exception:
                    pass
                logger.error(f"[Bridge] stderr: {stderr_out}")
                return False
            try:
                resp = self.health()
                if resp.get('ok'):
                    self._ready = True
                    logger.info(f"[Bridge] Ready on port {self.port} (attempt {attempt})")
                    return True
                else:
                    logger.debug(f"[Bridge] Health attempt {attempt}: {resp}")
            except Exception as e:
                logger.debug(f"[Bridge] Health attempt {attempt} exception: {e}")
            time.sleep(1.0)

        # Wait extra time for Bridge to start (health check may timeout but process still loading)
        logger.info("[Bridge] Waiting extra 15s for Bridge to fully start...")
        for _ in range(15):
            time.sleep(1.0)
            if self._process and self._process.poll() is not None:
                logger.error(f"[Bridge] Process died during extra wait (exit={self._process.returncode})")
                self._ready = False
                return False
            try:
                resp = self.health()
                if resp.get('ok'):
                    self._ready = True
                    logger.info("[Bridge] Ready after extra wait")
                    return True
            except Exception:
                pass

        # Port check: is anything listening?
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        port_open = sock.connect_ex(('127.0.0.1', self.port)) == 0
        sock.close()

        if not port_open:
            logger.error(f"[Bridge] Port {self.port} not listening — Bridge failed to start")
            self._ready = False
            return False

        logger.warning(f"[Bridge] Port {self.port} is listening but health check failed — proceeding anyway")
        self._ready = True
        return True

    def _post(self, path: str, body: dict, *, timeout: float = 120) -> dict:
        url = f'http://127.0.0.1:{self.port}{path}'
        data = json.dumps(body).encode('utf-8')
        req = urllib.request.Request(url, data=data, headers={'Content-Type': 'application/json'})
        try:
            resp = urllib.request.urlopen(req, timeout=timeout)
            result = json.loads(resp.read())
        except urllib.error.HTTPError as e:
            body_text = e.read().decode('utf-8', errors='replace')
            try:
                result = json.loads(body_text)
            except Exception:
                result = {'error': body_text[:500]}
            raise RuntimeError(f"Bridge HTTP {e.code}: {result.get('error', body_text[:200])}")
        except urllib.error.URLError as e:
            self._ready = False
            raise ConnectionError(f"Bridge unreachable: {e.reason}") from e

        if result.get('error'):
            raise RuntimeError(f"Bridge error: {result['error']}")
        return result
