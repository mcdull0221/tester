"""Phase 5 — TAPD integration client.

httpx-based REST client for bidirectional sync with TAPD (Tencent Agile Product Development).

Design:
- HTTP Basic Auth (user:password)
- Stub mode: no credentials configured → all methods are no-ops returning None
- Never throws: API errors logged as warnings, return None
- Idempotent: create_bug checks existing tapd_id before POST
"""
from __future__ import annotations

import os
from typing import Optional

import httpx
from loguru import logger


class TapdClient:
    """TAPD API client for bug management.

    Configuration via environment variables:
    - TAPD_API_USER: TAPD username
    - TAPD_API_PASSWORD: TAPD password/token
    - TAPD_WORKSPACE_ID: TAPD workspace/project ID

    Usage:
        client = TapdClient()
        if client.is_configured:
            tapd_id = client.create_bug(defect_dict)
    """

    BASE_URL = "https://api.tapd.cn"

    def __init__(
        self,
        api_user: str | None = None,
        api_password: str | None = None,
        workspace_id: str | None = None,
    ):
        self._api_user = api_user if api_user is not None else os.getenv("TAPD_API_USER", "")
        self._api_password = api_password if api_password is not None else os.getenv("TAPD_API_PASSWORD", "")
        self._workspace_id = workspace_id if workspace_id is not None else os.getenv("TAPD_WORKSPACE_ID", "")

    @property
    def is_configured(self) -> bool:
        """Whether TAPD credentials are configured."""
        return bool(self._api_user and self._api_password and self._workspace_id)

    # ── Bug CRUD ─────────────────────────────────────────────

    def create_bug(self, defect: dict) -> Optional[str]:
        """Create a TAPD bug from a local defect dict.

        Args:
            defect: Defect dict from DefectStore.get().

        Returns:
            TAPD bug ID (19-digit string), or None if not configured / API fails.
        """
        if not self.is_configured:
            logger.debug("[TapdClient] Not configured, skipping create_bug")
            return None

        if defect.get("tapd_id") and defect["tapd_id"].strip():
            logger.info(f"[TapdClient] Bug already has tapd_id={defect['tapd_id']}, skipping")
            return defect["tapd_id"]

        payload = self._build_create_payload(defect)
        try:
            resp = httpx.post(
                f"{self.BASE_URL}/bugs",
                auth=(self._api_user, self._api_password),
                json=payload,
                timeout=30,
            )
            if resp.status_code in (200, 201):
                data = resp.json()
                tapd_id = data.get("data", {}).get("Bug", {}).get("id", "")
                if tapd_id:
                    logger.info(f"[TapdClient] Created TAPD bug: {tapd_id}")
                    return str(tapd_id)
            logger.warning(
                f"[TapdClient] create_bug failed: HTTP {resp.status_code} {resp.text[:200]}"
            )
        except Exception as e:
            logger.warning(f"[TapdClient] create_bug error: {e}")

        return None

    def update_bug(self, tapd_id: str, fields: dict) -> bool:
        """Update a TAPD bug.

        Args:
            tapd_id: TAPD bug ID.
            fields: Fields to update (TAPD field names).

        Returns:
            True if successful.
        """
        if not self.is_configured:
            return False

        try:
            resp = httpx.put(
                f"{self.BASE_URL}/bugs/{tapd_id}",
                auth=(self._api_user, self._api_password),
                json=fields,
                timeout=30,
            )
            if resp.status_code in (200, 201):
                logger.info(f"[TapdClient] Updated TAPD bug {tapd_id}")
                return True
            logger.warning(
                f"[TapdClient] update_bug failed: HTTP {resp.status_code}"
            )
        except Exception as e:
            logger.warning(f"[TapdClient] update_bug error: {e}")

        return False

    def get_bug(self, tapd_id: str) -> Optional[dict]:
        """Get a TAPD bug by ID."""
        if not self.is_configured:
            return None

        try:
            resp = httpx.get(
                f"{self.BASE_URL}/bugs/{tapd_id}",
                auth=(self._api_user, self._api_password),
                params={"workspace_id": self._workspace_id},
                timeout=30,
            )
            if resp.status_code == 200:
                return resp.json()
        except Exception as e:
            logger.warning(f"[TapdClient] get_bug error: {e}")

        return None

    def list_bugs(
        self, status: str = "", limit: int = 50
    ) -> list[dict]:
        """List TAPD bugs with optional status filter."""
        if not self.is_configured:
            return []

        params = {"workspace_id": self._workspace_id, "limit": limit}
        if status:
            params["status"] = status

        try:
            resp = httpx.get(
                f"{self.BASE_URL}/bugs",
                auth=(self._api_user, self._api_password),
                params=params,
                timeout=30,
            )
            if resp.status_code == 200:
                data = resp.json()
                return data.get("data", [])
        except Exception as e:
            logger.warning(f"[TapdClient] list_bugs error: {e}")

        return []

    # ── Field Mapping (Local → TAPD) ─────────────────────────

    STATUS_MAP = {
        "新建": "new",
        "已确认": "acknowledged",
        "修复中": "in_progress",
        "已修复": "resolved",
        "待验收": "verified",
        "已关闭": "closed",
    }

    SEVERITY_MAP = {
        "致命": "fatal",
        "严重": "serious",
        "一般": "normal",
        "建议": "advice",
    }

    def _build_create_payload(self, defect: dict) -> dict:
        """Map local DefectStore fields to TAPD API payload."""
        return {
            "workspace_id": self._workspace_id,
            "title": defect.get("bug_title", "Untitled Bug")[:255],
            "severity": self.SEVERITY_MAP.get(
                defect.get("severity", "一般"), "normal"
            ),
            "priority_label": defect.get("priority", "P2"),
            "description": defect.get("description", ""),
            "current_owner": defect.get("assigned_to", ""),
            "reporter": defect.get("reported_by", "agent-web-01"),
        }

    @staticmethod
    def map_status_local_to_tapd(local_status: str) -> str:
        return TapdClient.STATUS_MAP.get(local_status, local_status)

    @staticmethod
    def map_status_tapd_to_local(tapd_status: str) -> str:
        reverse = {v: k for k, v in TapdClient.STATUS_MAP.items()}
        return reverse.get(tapd_status, tapd_status)
