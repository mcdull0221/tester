"""Phase 6 — Feishu Bitable bidirectional sync service.

Synchronizes defect records between local DefectStore and a Feishu Bitable
(multi-dimensional spreadsheet). Supports push (local→Bitable) and
pull/webhook (Bitable→local) sync.

Design:
- Schema auto-creation: creates columns on first use
- Record mapping: bitable_record_id column in defects table tracks mapping
- Webhook-driven: handle_record_changed processes Bitable webhook events
- Idempotent push: checks existing mapping before creating new records

Usage:
    from src.integrations.feishu_app_client import FeishuAppClient
    app = FeishuAppClient()
    sync = BitableSyncService(app, "app_token", "table_id")
    sync.push_defect("BUG-20260527-0001")
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Optional

from loguru import logger

from src.integrations.feishu_app_client import FeishuAppClient


# Bitable column definitions
BITABLE_COLUMNS = [
    {"field_name": "缺陷编号", "type": 1},       # Text
    {"field_name": "标题", "type": 1},           # Text
    {"field_name": "严重度", "type": 3},          # Single-select
    {"field_name": "状态", "type": 3},            # Single-select
    {"field_name": "处理人", "type": 1},          # Text
    {"field_name": "关联用例", "type": 1},        # Text
    {"field_name": "模块路径", "type": 1},        # Text
    {"field_name": "TAPD", "type": 1},           # Text (link URL)
    {"field_name": "创建时间", "type": 5},        # Date
    {"field_name": "前置条件", "type": 1},        # Text
    {"field_name": "测试步骤", "type": 1},        # Text
    {"field_name": "预期结果", "type": 1},        # Text
    {"field_name": "测试结果", "type": 1},        # Text
]


class BitableSyncService:
    """Bidirectional sync between DefectStore and Feishu Bitable.

    Configuration via environment variables:
    - BITABLE_APP_TOKEN: Bitable base token (from URL)
    - BITABLE_TABLE_ID: Table ID within the base

    Requires a configured FeishuAppClient for API access.
    """

    def __init__(
        self,
        app_client: Optional[FeishuAppClient] = None,
        app_token: str | None = None,
        table_id: str | None = None,
        db_path: str = "data/platform.db",
    ):
        self._app = app_client or FeishuAppClient()
        self._app_token = app_token or os.getenv("BITABLE_APP_TOKEN", "")
        self._table_id = table_id or os.getenv("BITABLE_TABLE_ID", "")
        self._db_path = db_path
        self._field_map: dict[str, str] = {}  # field_name → field_id

    @property
    def is_configured(self) -> bool:
        return (
            self._app.is_configured
            and bool(self._app_token)
            and bool(self._table_id)
        )

    # ── Schema Management ─────────────────────────────────────

    def ensure_table_schema(self) -> bool:
        """Ensure the Bitable has the required columns.

        Lists existing fields and creates any missing ones.
        Returns True if schema is ready, False on error.
        """
        if not self.is_configured:
            logger.warning("[Bitable] 未配置，跳过 schema 检查")
            return False

        # List existing fields
        data = self._app._feishu_get(
            f"/bitable/v1/apps/{self._app_token}/tables/{self._table_id}/fields",
        )
        if data.get("code") != 0:
            logger.error(f"[Bitable] 获取字段列表失败: {data.get('msg')}")
            return False

        existing = {
            f["field_name"]: f["field_id"]
            for f in data.get("data", {}).get("items", [])
        }

        # Create missing columns one by one
        missing = [c for c in BITABLE_COLUMNS if c["field_name"] not in existing]
        if missing:
            logger.info(
                f"[Bitable] 创建 {len(missing)} 个缺失列: "
                f"{[c['field_name'] for c in missing]}"
            )
            created = 0
            for col in missing:
                result = self._app._feishu_post(
                    f"/bitable/v1/apps/{self._app_token}/tables/{self._table_id}/fields",
                    {"field_name": col["field_name"], "type": col["type"]},
                )
                if result.get("code") == 0:
                    created += 1
                else:
                    logger.warning(
                        f"[Bitable] 创建列 '{col['field_name']}' 失败: "
                        f"code={result.get('code')} msg={result.get('msg')}"
                    )
            if created == 0 and missing:
                logger.error(f"[Bitable] 所有列创建失败")
                return False

            # Re-fetch to get new field IDs
            data = self._app._feishu_get(
                f"/bitable/v1/apps/{self._app_token}/tables/{self._table_id}/fields",
            )
            existing = {
                f["field_name"]: f["field_id"]
                for f in data.get("data", {}).get("items", [])
            }

        self._field_map = existing
        logger.info(f"[Bitable] Schema ready, {len(self._field_map)} 列")
        return True

    # ── Push (Local → Bitable) ────────────────────────────────

    def push_defect(self, bug_id: str) -> Optional[str]:
        """Push a single defect to Bitable.

        Returns:
            "created" — new Bitable record was created
            "updated" — existing record was updated
            None     — not configured, defect not found, or API error
        """
        if not self.is_configured:
            return None

        defect = self._get_defect(bug_id)
        if not defect:
            logger.warning(f"[Bitable] 缺陷不存在: {bug_id}")
            return None

        # Check if already mapped — update instead of create
        existing_record = defect.get("bitable_record_id", "")
        if existing_record:
            result = self._update_record(existing_record, defect)
            return "updated" if result else None

        if not self._field_map:
            self.ensure_table_schema()

        record_data = self._defect_to_bitable_fields(defect)
        if not record_data:
            return None

        result = self._app._feishu_post(
            f"/bitable/v1/apps/{self._app_token}/tables/{self._table_id}/records",
            {"fields": record_data},
        )
        if result.get("code") != 0:
            logger.warning(f"[Bitable] 创建记录失败: {result.get('msg')}")
            return None

        record_id = result.get("data", {}).get("record", {}).get("record_id", "")
        if record_id:
            self._set_bitable_record_id(bug_id, record_id)
            logger.info(f"[Bitable] 已推送 {bug_id} → record {record_id}")
            return "created"
        return None

    def push_all_open(self) -> int:
        """Push unsynced open defects to Bitable. Returns count of NEW records created.

        Already-synced defects are skipped (not updated) during periodic sync.
        Use push_defect() on individual defects for updates.
        """
        if not self.is_configured:
            return 0

        self.ensure_table_schema()

        from src.storage.defect_store import DefectStore
        store = DefectStore(self._db_path)
        try:
            defects = store.list_open()
        finally:
            store.close()

        new_count = 0
        updated_count = 0
        for d in defects:
            bug_id = d.get("bug_id", "")
            if not bug_id:
                continue
            try:
                status = self.push_defect(bug_id)
                if status == "created":
                    new_count += 1
                elif status == "updated":
                    updated_count += 1
            except Exception as e:
                logger.warning(f"[Bitable] Push {bug_id} failed: {e}")

        if new_count > 0 or updated_count > 0:
            logger.info(
                f"[Bitable] 同步完成: {new_count} 新建, {updated_count} 更新 "
                f"(共 {len(defects)} 条未关闭)"
            )
        return new_count

    # ── Pull (Bitable → Local) ────────────────────────────────

    def handle_record_changed(self, event: dict) -> Optional[str]:
        """Handle a bitable.record.changed_v1 webhook event.

        Processes record changes from Bitable and syncs status back
        to the local DefectStore.

        Returns the bug_id if status was synced, None otherwise.
        """
        record_id = event.get("record_id", "")
        if not record_id:
            return None

        # Fetch the record from Bitable
        result = self._app._feishu_get(
            f"/bitable/v1/apps/{self._app_token}/tables/{self._table_id}/records/{record_id}",
        )
        if result.get("code") != 0:
            logger.warning(f"[Bitable] 获取记录失败: {result.get('msg')}")
            return None

        fields = result.get("data", {}).get("record", {}).get("fields", {})

        # Find the local defect by bug_id field
        bug_id = ""
        for field_name, value in fields.items():
            if "缺陷编号" in field_name or field_name == "bug_id":
                bug_id = str(value) if value else ""
                break

        if not bug_id:
            logger.debug("[Bitable] Record change without bug_id, ignoring")
            return None

        # Sync status if changed
        bitable_status = ""
        for field_name, value in fields.items():
            if field_name == "状态":
                bitable_status = str(value) if value else ""
                break

        if not bitable_status:
            return bug_id

        # Map Bitable status → local status
        status_map = {
            "新建": "新建",
            "已确认": "已确认",
            "修复中": "修复中",
            "已修复": "已修复",
            "待验收": "待验收",
            "已关闭": "已关闭",
        }
        local_status = status_map.get(str(bitable_status).strip())
        if not local_status:
            return bug_id

        defect = self._get_defect(bug_id)
        if not defect:
            logger.debug(f"[Bitable] 本地无此缺陷: {bug_id}")
            return bug_id

        current = defect.get("status", "")
        if current == local_status:
            return bug_id  # No change needed

        from src.storage.defect_store import DefectStore, validate_transition
        store = DefectStore(self._db_path)
        try:
            validate_transition(current, local_status)
            store.update_status(bug_id, local_status)
            logger.info(
                f"[Bitable] 状态同步: {bug_id} {current} → {local_status}"
            )
        except ValueError as e:
            logger.warning(
                f"[Bitable] 状态转换拒绝: {bug_id} {current} → {local_status}: {e}"
            )
        finally:
            store.close()

        return bug_id

    # ── Internal Helpers ──────────────────────────────────────

    def _get_defect(self, bug_id: str) -> dict | None:
        """Get a defect dict from local store."""
        from src.storage.defect_store import DefectStore
        store = DefectStore(self._db_path)
        try:
            return store.get(bug_id)
        finally:
            store.close()

    def _set_bitable_record_id(self, bug_id: str, record_id: str) -> None:
        """Store the Bitable record_id for a defect."""
        from src.storage.defect_store import DefectStore
        store = DefectStore(self._db_path)
        try:
            store._conn.execute(
                "UPDATE defects SET bitable_record_id = ? WHERE bug_id = ?",
                (record_id, bug_id),
            )
            store._conn.commit()
        finally:
            store.close()

    def _defect_to_bitable_fields(self, defect: dict) -> dict:
        """Convert a defect dict to Bitable field values.

        Returns a dict of {field_name: value} for use in Bitable API calls.
        The API expects field names (e.g. "缺陷编号"), not field IDs (e.g. "fldXXXX").
        """
        if not self._field_map:
            return {}

        def f(name: str, value):
            if not value or name not in self._field_map:
                return None
            return (name, value)

        pairs = [
            f("缺陷编号", defect.get("bug_id", "")),
            f("标题", defect.get("bug_title", "")),
            f("严重度", defect.get("severity", "")),
            f("状态", defect.get("status", "新建")),
            f("处理人", defect.get("assigned_to", "")),
            f("关联用例", defect.get("case_id", "")),
            f("模块路径", defect.get("module_path", "")),
            f("TAPD", _build_tapd_text(defect.get("tapd_id", ""))),
            f("创建时间", _to_millis(defect.get("created_at", ""))),
            f("前置条件", defect.get("preconditions", "")),
            f("测试步骤", defect.get("test_steps", "")),
            f("预期结果", defect.get("expected_result", "")),
            f("测试结果", defect.get("test_result", "")),
        ]

        return {name: val for pair in pairs if pair is not None for name, val in [pair]}

    def _update_record(self, record_id: str, defect: dict) -> str:
        """Update an existing Bitable record."""
        record_data = self._defect_to_bitable_fields(defect)
        if not record_data:
            return record_id

        result = self._app._feishu_put(
            f"/bitable/v1/apps/{self._app_token}/tables/{self._table_id}/records/{record_id}",
            {"fields": record_data},
        )
        if result.get("code") != 0:
            logger.warning(f"[Bitable] 更新记录失败: {result.get('msg')}")
        else:
            logger.debug(f"[Bitable] 已更新 record {record_id}")
        return record_id

    def update_defect_status(
        self, bug_id: str, status: str, handler: str = ""
    ) -> bool:
        """Update a defect's status (and optionally handler) in Bitable.

        Called from card action handlers to sync button clicks to Bitable.
        Uses partial update — only sends the fields that changed.

        Returns True on success, False if not configured or record not found.
        """
        if not self.is_configured:
            return False

        defect = self._get_defect(bug_id)
        if not defect:
            logger.warning(f"[Bitable] update_defect_status: 缺陷不存在 {bug_id}")
            return False

        record_id = defect.get("bitable_record_id", "")
        if not record_id:
            # Try push first if not yet synced
            logger.debug(f"[Bitable] {bug_id} 未同步到 Bitable，先推送")
            self.push_defect(bug_id)
            defect = self._get_defect(bug_id)
            record_id = (defect or {}).get("bitable_record_id", "")
            if not record_id:
                return False

        if not self._field_map:
            self.ensure_table_schema()

        fields: dict[str, str] = {}
        if "状态" in self._field_map:
            fields["状态"] = status
        if handler and "处理人" in self._field_map:
            fields["处理人"] = handler

        if not fields:
            return False

        result = self._app._feishu_put(
            f"/bitable/v1/apps/{self._app_token}/tables/{self._table_id}/records/{record_id}",
            {"fields": fields},
        )
        if result.get("code") != 0:
            logger.warning(
                f"[Bitable] 更新状态失败 {bug_id} → {status}: "
                f"code={result.get('code')} msg={result.get('msg')}"
            )
            return False

        logger.info(f"[Bitable] 状态已同步: {bug_id} → {status}" +
                    (f" (处理人: {handler})" if handler else ""))
        return True


def _build_tapd_text(tapd_id: str) -> str:
    """Build a TAPD URL string for the Text-type TAPD field."""
    if not tapd_id:
        return ""
    return f"https://www.tapd.cn/{tapd_id}"


def _to_millis(iso_str: str) -> int:
    """Convert ISO datetime to milliseconds since epoch for Bitable date field."""
    if not iso_str:
        return 0
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except (ValueError, TypeError):
        return 0
