"""API 步骤详情扩展表 — 1:1 关联 test_steps 的 API 执行字段。

替代直接在 TestStep dataclass 中塞入 api_* 字段的方案，
避免宽表污染，支持独立演化（GraphQL、WebSocket 等）。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from loguru import logger

from src.storage.migration import SchemaMigration


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS api_step_details (
    case_id     TEXT NOT NULL,
    step_index  INTEGER NOT NULL,
    api_method  TEXT DEFAULT '',
    api_url     TEXT DEFAULT '',
    api_headers TEXT DEFAULT '',
    api_body    TEXT DEFAULT '',
    api_query_params TEXT DEFAULT '',
    api_expected_status INTEGER DEFAULT 0,
    api_expected_body TEXT DEFAULT '',
    api_extract TEXT DEFAULT '',
    response_snapshot TEXT DEFAULT '',
    PRIMARY KEY (case_id, step_index)
);
"""


class ApiStepStore(SchemaMigration):
    """管理 api_step_details 表的 CRUD 操作。"""

    _migrations = [
        (1, "baseline: api_step_details table", ""),
    ]

    def __init__(self, db_path: str = "data/platform.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(CREATE_TABLE_SQL)
        self._conn.commit()
        self._apply_migrations()

    def upsert(self, case_id: str, step_index: int, **kwargs) -> None:
        """插入或更新单条 API 步骤详情。

        kwargs 支持的字段：
            api_method, api_url, api_headers, api_body,
            api_query_params, api_expected_status, api_expected_body,
            api_extract, response_snapshot
        """
        fields = [
            "api_method", "api_url", "api_headers", "api_body",
            "api_query_params", "api_expected_status", "api_expected_body",
            "api_extract", "response_snapshot",
        ]
        # 构建动态 INSERT OR REPLACE
        cols = ["case_id", "step_index"] + [f for f in fields if f in kwargs]
        placeholders = ", ".join(["?"] * len(cols))
        col_names = ", ".join(cols)
        values = [case_id, step_index] + [kwargs[f] for f in fields if f in kwargs]

        self._conn.execute(
            f"INSERT OR REPLACE INTO api_step_details ({col_names}) VALUES ({placeholders})",
            values,
        )
        self._conn.commit()

    def upsert_many(self, case_id: str, details: list[dict]) -> None:
        """批量插入/更新 API 步骤详情。

        details: [{"step_index": 0, "api_method": "POST", ...}, ...]
        """
        for d in details:
            idx = d.pop("step_index", 0)
            self.upsert(case_id, idx, **d)
        self._conn.commit()

    def get(self, case_id: str, step_index: int) -> dict | None:
        """获取单条 API 步骤详情。"""
        row = self._conn.execute(
            "SELECT * FROM api_step_details WHERE case_id=? AND step_index=?",
            (case_id, step_index),
        ).fetchone()
        return dict(row) if row else None

    def get_all(self, case_id: str) -> dict[int, dict]:
        """获取用例的所有 API 步骤详情，返回 {step_index: detail_dict}。"""
        rows = self._conn.execute(
            "SELECT * FROM api_step_details WHERE case_id=? ORDER BY step_index",
            (case_id,),
        ).fetchall()
        return {row["step_index"]: dict(row) for row in rows}

    def delete(self, case_id: str) -> None:
        """删除用例的所有 API 步骤详情。"""
        self._conn.execute(
            "DELETE FROM api_step_details WHERE case_id=?", (case_id,),
        )
        self._conn.commit()

    def has_api_steps(self, case_id: str) -> bool:
        """检查用例是否有 API 步骤详情。"""
        row = self._conn.execute(
            "SELECT 1 FROM api_step_details WHERE case_id=? LIMIT 1",
            (case_id,),
        ).fetchone()
        return row is not None

    def update_snapshot(self, case_id: str, step_index: int, snapshot: str) -> None:
        """更新响应快照（用于契约检测）。"""
        self._conn.execute(
            "UPDATE api_step_details SET response_snapshot=? WHERE case_id=? AND step_index=?",
            (snapshot, case_id, step_index),
        )
        self._conn.commit()
