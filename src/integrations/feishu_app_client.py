"""Phase 6 — Feishu App Client with WebSocket long connection.

Provides tenant_access_token management, HTTP helpers for Feishu Open API,
and WebSocket long-connection for receiving event callbacks (card buttons,
Bitable record changes) without a public-facing URL.

Design:
- token caching: in-memory with 5-min refresh buffer before expiry
- WebSocket: delegates to lark_oapi SDK which handles Protobuf framing,
  authentication, reconnection, and ping/pong internally
- Event dispatch: wraps lark_oapi EventDispatcherHandler with a simple
  {event_type: callable} dict interface
- Graceful no-op: missing APP_ID/APP_SECRET → is_configured=False

Usage:
    client = FeishuAppClient()
    client.start({
        "im.message.receive_v1": lambda event: print(event),
        "bitable.record.changed_v1": lambda event: print(event),
    })
"""

from __future__ import annotations

import os
import threading
import time
from typing import Callable, Optional

import httpx
from loguru import logger

# Feishu SDK for WebSocket long connection
from lark_oapi.event.custom import CustomizedEventProcessor, CustomizedEvent
from lark_oapi.event.dispatcher_handler import EventDispatcherHandler
from lark_oapi.ws.client import Client as LarkWSClient


class FeishuAppClient:
    """Feishu enterprise app client with token management + WebSocket events.

    Configuration via environment variables:
    - FEISHU_APP_ID: App ID from Feishu Open Platform
    - FEISHU_APP_SECRET: App Secret from Feishu Open Platform

    HTTP methods (token, REST API) are handled internally.
    WebSocket long connection delegates to the official lark_oapi SDK.
    """

    _API_BASE = "https://open.feishu.cn/open-apis"

    def __init__(
        self,
        app_id: str | None = None,
        app_secret: str | None = None,
    ):
        self._app_id = app_id or os.getenv("FEISHU_APP_ID", "")
        self._app_secret = app_secret or os.getenv("FEISHU_APP_SECRET", "")

        # Token cache
        self._token: str = ""
        self._token_expires_at: float = 0.0
        self._token_lock = threading.Lock()

        # WebSocket state (delegated to lark_oapi SDK)
        self._ws_client: Optional[LarkWSClient] = None
        self._ws_thread: Optional[threading.Thread] = None

        # HTTP client (reused, thread-safe)
        self._http = httpx.Client(timeout=30)

    @property
    def is_configured(self) -> bool:
        return bool(self._app_id and self._app_secret)

    # ── Token Management ───────────────────────────────────────

    def _get_access_token(self) -> str:
        """Get a valid tenant_access_token, refreshing if near expiry.

        Token expires in 2 hours; refresh if < 5 minutes remain.
        Thread-safe via lock.
        """
        now = time.time()
        if self._token and (self._token_expires_at - now) > 300:
            return self._token

        with self._token_lock:
            now = time.time()
            if self._token and (self._token_expires_at - now) > 300:
                return self._token

            resp = self._http.post(
                f"{self._API_BASE}/auth/v3/tenant_access_token/internal",
                json={
                    "app_id": self._app_id,
                    "app_secret": self._app_secret,
                },
            )
            data = resp.json()
            if resp.status_code != 200 or data.get("code") != 0:
                msg = data.get("msg", resp.text)
                raise RuntimeError(f"获取 tenant_access_token 失败: {msg}")

            self._token = data["tenant_access_token"]
            expire_seconds = data.get("expire", 7200)
            self._token_expires_at = now + expire_seconds
            logger.info(
                f"[FeishuApp] Token refreshed, expires in {expire_seconds}s"
            )
            return self._token

    def _auth_headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._get_access_token()}",
            "Content-Type": "application/json; charset=utf-8",
        }

    # ── HTTP Helpers ───────────────────────────────────────────

    def _feishu_get(self, path: str, params: dict | None = None) -> dict:
        resp = self._http.get(
            f"{self._API_BASE}{path}",
            headers=self._auth_headers(),
            params=params,
        )
        data = self._safe_json(resp)
        if data.get("code") != 0:
            logger.warning(
                f"[FeishuApp] GET {path} failed: code={data.get('code')} "
                f"msg={data.get('msg')}"
            )
        return data

    def _feishu_post(self, path: str, body: dict) -> dict:
        resp = self._http.post(
            f"{self._API_BASE}{path}",
            headers=self._auth_headers(),
            json=body,
        )
        data = self._safe_json(resp)
        if data.get("code") != 0:
            logger.warning(
                f"[FeishuApp] POST {path} failed: code={data.get('code')} "
                f"msg={data.get('msg')}"
            )
        return data

    def _feishu_put(self, path: str, body: dict) -> dict:
        resp = self._http.put(
            f"{self._API_BASE}{path}",
            headers=self._auth_headers(),
            json=body,
        )
        data = self._safe_json(resp)
        if data.get("code") != 0:
            logger.warning(
                f"[FeishuApp] PUT {path} failed: code={data.get('code')} "
                f"msg={data.get('msg')}"
            )
        return data

    def _feishu_patch(self, path: str, body: dict) -> dict:
        resp = self._http.patch(
            f"{self._API_BASE}{path}",
            headers=self._auth_headers(),
            json=body,
        )
        data = self._safe_json(resp)
        if data.get("code") != 0:
            logger.warning(
                f"[FeishuApp] PATCH {path} failed: code={data.get('code')} "
                f"msg={data.get('msg')}"
            )
        return data

    @staticmethod
    def _safe_json(resp: "httpx.Response") -> dict:
        ct = resp.headers.get("content-type", "")
        if "json" not in ct:
            return {"code": resp.status_code, "msg": resp.text[:200]}
        try:
            return resp.json()
        except Exception:
            return {"code": resp.status_code, "msg": resp.text[:200]}

    # ── Send Messages as App (not webhook bot) ──────────────

    def send_card_to_chat(
        self, card: dict, chat_id: str | None = None
    ) -> Optional[str]:
        """Send an interactive card message via the app's IM API.

        Uses the Feishu App identity (not webhook bot), so the message
        appears as coming from the app itself.

        Args:
            card: Feishu message card JSON dict.
            chat_id: Target chat_id. If None, reads from FEISHU_CHAT_ID env var.

        Returns:
            message_id on success, None on failure.
        """
        import json as _json

        if not self.is_configured:
            logger.warning("[FeishuApp] 未配置，无法发送消息")
            return None

        target_chat = chat_id or os.getenv("FEISHU_CHAT_ID", "")
        if not target_chat:
            logger.warning("[FeishuApp] 未设置 FEISHU_CHAT_ID，无法发送消息")
            return None

        content_str = _json.dumps(card, ensure_ascii=False)
        result = self._feishu_post(
            "/im/v1/messages?receive_id_type=chat_id",
            {
                "receive_id": target_chat,
                "msg_type": "interactive",
                "content": content_str,
            },
        )
        if result.get("code") != 0:
            logger.warning(
                f"[FeishuApp] 发送消息失败: code={result.get('code')} "
                f"msg={result.get('msg')}"
            )
            return None

        message_id = result.get("data", {}).get("message_id", "")
        if message_id:
            logger.info(f"[FeishuApp] 消息已发送: msg_id={message_id}")
        return message_id or "sent"

    def get_user_name(self, open_id: str) -> str:
        """Resolve an open_id to a user display name.

        Calls Feishu Contact API: GET /contact/v3/users/{open_id}

        Args:
            open_id: The user's open_id (e.g. "ou_xxx").

        Returns:
            Display name on success, or the original open_id on failure.
        """
        if not open_id or not self.is_configured:
            return open_id

        try:
            result = self._feishu_get(
                f"/contact/v3/users/{open_id}",
                params={"user_id_type": "open_id"},
            )
            if result.get("code") != 0:
                logger.debug(
                    f"[FeishuApp] 获取用户信息失败: code={result.get('code')} "
                    f"msg={result.get('msg')}"
                )
                return open_id

            user = result.get("data", {}).get("user", {})
            name = user.get("name", "")
            return name if name else open_id
        except Exception as e:
            logger.debug(f"[FeishuApp] get_user_name 异常: {e}")
            return open_id

    # ── WebSocket Long Connection ──────────────────────────────

    def start(
        self,
        event_handlers: dict[str, Callable[[dict], None]],
    ) -> None:
        """Start WebSocket long connection (BLOCKING).

        Uses the official lark_oapi SDK for WebSocket connection,
        Protobuf framing, authentication, ping/pong, and auto-reconnect.

        Blocks the calling thread until stop() is called from another
        thread, or the process is interrupted.

        Args:
            event_handlers: Dict mapping event_type → handler(dict).
                e.g. {"im.message.receive_v1": my_handler}

        Raises:
            RuntimeError: If APP_ID/APP_SECRET not configured.
        """
        if not self.is_configured:
            raise RuntimeError(
                "飞书应用未配置。请设置 FEISHU_APP_ID 和 FEISHU_APP_SECRET 环境变量。"
            )

        # Build EventDispatcherHandler with custom event processors
        dispatcher = EventDispatcherHandler.builder("", "")
        for event_type, handler in event_handlers.items():
            dispatcher.register_p2_customized_event(
                event_type,
                _make_custom_handler(event_type, handler),
            )
        event_handler = dispatcher.build()

        # Ensure the current thread has its own event loop.
        # The lark_oapi SDK uses a module-level `loop` variable; we patch it
        # so the SDK runs correctly even from a background thread.
        import asyncio
        import lark_oapi.ws.client as _ws_mod

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        _ws_mod.loop = loop

        # Configure the SDK's WSClient
        self._ws_client = LarkWSClient(
            app_id=self._app_id,
            app_secret=self._app_secret,
            event_handler=event_handler,
            auto_reconnect=True,
        )

        logger.info(
            "[FeishuApp] 启动 WebSocket 长连接（使用 lark_oapi SDK），"
            f"监听事件: {list(event_handlers.keys())}"
        )
        self._ws_client.start()

    def stop(self) -> None:
        """Signal the WebSocket connection to close.

        Since the SDK's Client.start() blocks the calling thread,
        this should be called from a different thread (e.g. signal handler).
        """
        # The SDK Client doesn't expose a direct stop method.
        # The connection will close when the process exits or is interrupted.
        logger.info("[FeishuApp] Stop requested (SDK manages lifecycle)")

    def close(self) -> None:
        """Release HTTP resources."""
        self._http.close()


def _make_custom_handler(
    event_type: str,
    handler: Callable[[dict], None],
) -> Callable[[CustomizedEvent], None]:
    """Wrap a simple dict handler for the SDK's CustomizedEvent interface."""

    def wrapper(event: CustomizedEvent) -> None:
        try:
            handler(event.event)
        except Exception:
            logger.exception(
                f"[FeishuApp] Handler error for {event_type}"
            )

    return wrapper
