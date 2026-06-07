"""Phase 5 — Feishu (Lark) Webhook Notification client.

Sends structured card messages to Feishu groups via webhook URL.

Design:
- Webhook POST (方案C from design doc) — simplest, zero-approval
- Graceful no-op: no URL configured → all sends are silent no-ops
- Never throws: POST failures logged as warnings
- Card format: Feishu message card JSON with title + markdown body + optional actions
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Optional

import httpx
from loguru import logger


class FeishuNotifier:
    """Feishu webhook notification client.

    Configuration via environment variables:
    - FEISHU_WEBHOOK_URL: Webhook URL (required for notifications)
    - FEISHU_WEBHOOK_SECRET: Optional signing secret

    Usage:
        notifier = FeishuNotifier()
        notifier.test_plan_complete("每日冒烟", 12, 11, 1, 45000)
    """

    def __init__(
        self,
        webhook_url: str | None = None,
        webhook_secret: str | None = None,
    ):
        self._url = webhook_url if webhook_url is not None else os.getenv("FEISHU_WEBHOOK_URL", "")
        self._secret = webhook_secret if webhook_secret is not None else os.getenv("FEISHU_WEBHOOK_SECRET", "")

    @property
    def is_configured(self) -> bool:
        """Whether Feishu webhook is configured."""
        return bool(self._url)

    # ── Event Templates ──────────────────────────────────────

    def test_plan_complete(
        self,
        plan_name: str,
        total: int,
        passed: int,
        failed: int,
        duration_ms: int,
    ) -> Optional[str]:
        """Notify that a test plan execution has completed."""
        pass_rate = round(passed / max(total, 1) * 100, 1)
        emoji = "✅" if failed == 0 else "⚠️" if pass_rate >= 80 else "❌"

        card = self._build_card(
            title=f"{emoji} 测试计划执行完成: {plan_name}",
            content=(
                f"**计划名称**: {plan_name}\n"
                f"**执行时间**: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}\n"
                f"**耗时**: {duration_ms // 1000}s\n\n"
                f"**用例总数**: {total}\n"
                f"**通过**: {passed}  |  **失败**: {failed}\n"
                f"**通过率**: {pass_rate}%"
            ),
        )
        return self._send(card)

    def bug_created(
        self,
        bug_id: str,
        title: str,
        severity: str,
        tapd_url: str = "",
    ) -> Optional[str]:
        """Notify that a new defect has been created (plain notification, no buttons)."""
        sev_emoji = {"致命": "🔴", "严重": "🟠", "一般": "🟡", "建议": "🟢"}.get(severity, "📌")

        lines = [
            f"{sev_emoji} **新缺陷已创建**",
            f"",
            f"**编号**: {bug_id}",
            f"**标题**: {title[:100]}",
            f"**严重程度**: {severity}",
        ]
        if tapd_url:
            lines.append(f"**TAPD**: [查看详情]({tapd_url})")

        card = self._build_card(
            title=f"{sev_emoji} 新缺陷: {title[:60]}",
            content="\n".join(lines),
        )
        return self._send(card)

    def bug_created_with_buttons(
        self,
        bug_id: str,
        title: str,
        severity: str,
        tapd_url: str = "",
    ) -> Optional[str]:
        """Notify that a new defect has been created, with action buttons.

        Buttons:
        - ✅ 已修复 → posts action=accept back via WebSocket
        - ❌ 仍有问题 → posts action=reopen back via WebSocket

        The message_id returned can be stored for later card updates.
        """
        sev_emoji = {"致命": "🔴", "严重": "🟠", "一般": "🟡", "建议": "🟢"}.get(severity, "📌")

        lines = [
            f"{sev_emoji} **新缺陷已创建**",
            f"",
            f"**编号**: {bug_id}",
            f"**标题**: {title[:100]}",
            f"**严重程度**: {severity}",
        ]
        if tapd_url:
            lines.append(f"**TAPD**: [查看详情]({tapd_url})")

        actions = [
            {
                "tag": "button",
                "text": {"tag": "plain_text", "content": "✅ 已修复"},
                "type": "primary",
                "value": json.dumps({"action": "accept", "bug_id": bug_id}),
            },
            {
                "tag": "button",
                "text": {"tag": "plain_text", "content": "❌ 仍有问题"},
                "type": "danger",
                "value": json.dumps({"action": "reopen", "bug_id": bug_id}),
            },
        ]

        card = self._build_card(
            title=f"{sev_emoji} 新缺陷: {title[:60]}",
            content="\n".join(lines),
            actions=actions,
        )
        return self._send(card)

    def bug_resolved(
        self, bug_id: str, title: str
    ) -> Optional[str]:
        """Notify that a defect has been resolved."""
        card = self._build_card(
            title=f"✅ 缺陷已修复: {bug_id}",
            content=(
                f"**编号**: {bug_id}\n"
                f"**标题**: {title[:100]}\n"
                f"**状态**: 已修复，等待验收"
            ),
        )
        return self._send(card)

    def acceptance_failed(
        self, bug_id: str, reason: str
    ) -> Optional[str]:
        """Notify that acceptance verification failed."""
        card = self._build_card(
            title=f"❌ 验收失败: {bug_id}",
            content=(
                f"**编号**: {bug_id}\n"
                f"**原因**: {reason[:200]}\n"
                f"**状态**: 已重新打开，请重新修复"
            ),
        )
        return self._send(card)

    # ── Card Update ──────────────────────────────────────────

    def update_card_message(
        self,
        msg_id: str,
        status: str,
        note: str = "",
    ) -> Optional[str]:
        """Update an existing card to reflect new defect status.

        Note: Webhook-based card update has limited API support.
        This replaces the card with an updated version.

        Args:
            msg_id: The original message_id from bug_created_with_buttons.
            status: New status label (e.g. "待验收", "已关闭").
            note: Optional note to add.
        """
        status_emoji = {
            "待验收": "🔄",
            "已关闭": "✅",
            "修复中": "🔧",
            "新建": "🆕",
        }.get(status, "📌")

        lines = [f"{status_emoji} **状态更新: {status}**"]
        if note:
            lines.append(f"\n{note}")

        card = self._build_card(
            title=f"{status_emoji} 缺陷状态变更",
            content="\n".join(lines),
        )
        return self._send(card)

    # ── Low-level Send ────────────────────────────────────────

    def send_text(self, text: str) -> Optional[str]:
        """Send a simple text message. Returns 'sent' on success, None on failure."""
        if not self._url:
            return None
        try:
            resp = httpx.post(
                self._url,
                json={"msg_type": "text", "content": {"text": text}},
                timeout=15,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("code") == 0 or data.get("StatusCode") == 0:
                    msg_id = data.get("data", {}).get("message_id", "") or "sent"
                    logger.debug(f"[Feishu] Sent text, msg_id={msg_id}")
                    return msg_id
            logger.warning(f"[Feishu] send_text failed: HTTP {resp.status_code}")
        except Exception as e:
            logger.warning(f"[Feishu] send_text error: {e}")
        return None

    def send_card(self, card: dict) -> Optional[str]:
        """Send a Feishu card message.

        Args:
            card: Feishu message card JSON dict.
        """
        return self._send(card)

    def _send(self, card: dict) -> Optional[str]:
        """Internal send with graceful no-op when unconfigured.

        Returns 'sent' on success (webhook returns no message_id),
        or the actual message_id if available, or None on failure.
        """
        if not self._url:
            return None
        try:
            resp = httpx.post(
                self._url,
                json={"msg_type": "interactive", "card": card},
                timeout=15,
            )
            if resp.status_code == 200:
                data = resp.json()
                if data.get("code") == 0 or data.get("StatusCode") == 0:
                    msg_id = data.get("data", {}).get("message_id", "") or "sent"
                    logger.debug(f"[Feishu] Sent card, msg_id={msg_id}")
                    return msg_id
            logger.warning(f"[Feishu] send_card failed: HTTP {resp.status_code} {resp.text[:200]}")
        except Exception as e:
            logger.warning(f"[Feishu] send_card error: {e}")
        return None

    def _build_card(
        self,
        title: str,
        content: str,
        actions: list[dict] | None = None,
    ) -> dict:
        """Build a Feishu message card.

        Args:
            title: Card header title.
            content: Markdown body content.
            actions: Optional list of Feishu action elements (buttons, etc.).
        """
        elements: list[dict] = [
            {
                "tag": "markdown",
                "content": content,
            },
        ]

        if actions:
            elements.append({
                "tag": "action",
                "actions": actions,
            })

        elements.append({"tag": "hr"})
        elements.append({
            "tag": "note",
            "elements": [
                {
                    "tag": "plain_text",
                    "content": f"智能体自动化测试平台 | {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}",
                }
            ],
        })

        return {
            "header": {
                "title": {"tag": "plain_text", "content": title},
                "template": "blue",
            },
            "elements": elements,
        }
