"""接口测试用例存储（SQLite CRUD）。"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from src.storage.api_case_model import ApiCase


class ApiCaseStore:
    """SQLite 存储接口测试用例。"""

    # ── Schema Migrations ──
    _migrations = [
        (1, "baseline: api_cases table", ""),
    ]

    _CREATE_TABLE = """
    CREATE TABLE IF NOT EXISTS api_cases (
        id TEXT PRIMARY KEY,
        module TEXT NOT NULL,
        case_no TEXT NOT NULL,
        api_url TEXT NOT NULL,
        method TEXT NOT NULL DEFAULT 'GET',
        url_params TEXT DEFAULT '{}',
        form_params TEXT DEFAULT '{}',
        json_params TEXT DEFAULT '{}',
        expected_status INTEGER DEFAULT 200,
        expected_body TEXT DEFAULT '',
        remark TEXT DEFAULT '',
        extract_params TEXT DEFAULT '',
        required_params TEXT DEFAULT '',
        base_url TEXT DEFAULT '',
        source_type TEXT DEFAULT '',
        project_name TEXT DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """

    def __init__(self, db_path: str = "data/platform.db"):
        self.db_path = Path(db_path)
        self._conn = sqlite3.connect(str(self.db_path))
        self._conn.row_factory = sqlite3.Row
        self._ensure_table()
        self._run_migrations()

    def _ensure_table(self) -> None:
        self._conn.executescript(self._CREATE_TABLE)
        self._conn.commit()

    def _run_migrations(self) -> None:
        """Apply pending schema migrations."""
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS api_case_migrations "
            "(version INTEGER PRIMARY KEY, description TEXT, applied_at TEXT)"
        )
        applied = {
            r[0]
            for r in self._conn.execute(
                "SELECT version FROM api_case_migrations"
            ).fetchall()
        }
        for version, description, sql in self._migrations:
            if version not in applied:
                if sql:
                    self._conn.executescript(sql)
                self._conn.execute(
                    "INSERT INTO api_case_migrations VALUES (?, ?, ?)",
                    (version, description, datetime.now().isoformat()[:19]),
                )
                self._conn.commit()
                logger.info(f"[ApiCaseStore] Migration v{version}: {description}")

    # ── CRUD ──

    def insert(self, case: ApiCase) -> str:
        """插入一条接口用例，返回 ID。"""
        case.updated_at = datetime.now().isoformat()[:19]
        if not case.created_at:
            case.created_at = case.updated_at

        d = case.to_dict()
        cols = ", ".join(d.keys())
        placeholders = ", ".join(["?"] * len(d))
        self._conn.execute(
            f"INSERT INTO api_cases ({cols}) VALUES ({placeholders})",
            list(d.values()),
        )
        self._conn.commit()
        return case.id

    def insert_batch(self, cases: list[ApiCase]) -> list[str]:
        """批量插入，返回 ID 列表。"""
        ids = []
        for case in cases:
            ids.append(self.insert(case))
        return ids

    def get(self, case_id: str) -> Optional[ApiCase]:
        """按 ID 查询。"""
        row = self._conn.execute(
            "SELECT * FROM api_cases WHERE id = ?", (case_id,)
        ).fetchone()
        return ApiCase.from_dict(dict(row)) if row else None

    def list_all(
        self,
        project_name: str = "",
        module: str = "",
        limit: int = 500,
        offset: int = 0,
    ) -> list[ApiCase]:
        """列表查询（支持过滤）。"""
        sql = "SELECT * FROM api_cases WHERE 1=1"
        params: list = []
        if project_name:
            sql += " AND project_name = ?"
            params.append(project_name)
        if module:
            sql += " AND module = ?"
            params.append(module)
        sql += " ORDER BY created_at DESC LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = self._conn.execute(sql, params).fetchall()
        return [ApiCase.from_dict(dict(r)) for r in rows]

    def count(self, project_name: str = "", module: str = "") -> int:
        """统计数量。"""
        sql = "SELECT COUNT(*) FROM api_cases WHERE 1=1"
        params: list = []
        if project_name:
            sql += " AND project_name = ?"
            params.append(project_name)
        if module:
            sql += " AND module = ?"
            params.append(module)
        return self._conn.execute(sql, params).fetchone()[0]

    def update(self, case: ApiCase) -> None:
        """更新用例。"""
        case.updated_at = datetime.now().isoformat()[:19]
        d = case.to_dict()
        d.pop("id")
        d.pop("created_at")
        sets = ", ".join(f"{k} = ?" for k in d.keys())
        self._conn.execute(
            f"UPDATE api_cases SET {sets} WHERE id = ?",
            list(d.values()) + [case.id],
        )
        self._conn.commit()

    def delete(self, case_id: str) -> None:
        """删除用例。"""
        self._conn.execute("DELETE FROM api_cases WHERE id = ?", (case_id,))
        self._conn.commit()

    def delete_batch(self, case_ids: list[str]) -> int:
        """批量删除，返回删除行数。"""
        if not case_ids:
            return 0
        placeholders = ",".join(["?"] * len(case_ids))
        cursor = self._conn.execute(
            f"DELETE FROM api_cases WHERE id IN ({placeholders})", case_ids
        )
        self._conn.commit()
        return cursor.rowcount

    def delete_by_project(self, project_name: str) -> int:
        """按项目删除全部接口用例。"""
        cursor = self._conn.execute(
            "DELETE FROM api_cases WHERE project_name = ?", (project_name,)
        )
        self._conn.commit()
        return cursor.rowcount

    # ── 统计 ──

    def stats_by_module(self, project_name: str = "") -> dict[str, int]:
        """按模块统计用例数。"""
        sql = "SELECT module, COUNT(*) as cnt FROM api_cases"
        params: list = []
        if project_name:
            sql += " WHERE project_name = ?"
            params.append(project_name)
        sql += " GROUP BY module ORDER BY cnt DESC"
        rows = self._conn.execute(sql, params).fetchall()
        return {r["module"]: r["cnt"] for r in rows}

    def stats_by_method(self, project_name: str = "") -> dict[str, int]:
        """按请求方式统计。"""
        sql = "SELECT method, COUNT(*) as cnt FROM api_cases"
        params: list = []
        if project_name:
            sql += " WHERE project_name = ?"
            params.append(project_name)
        sql += " GROUP BY method ORDER BY cnt DESC"
        rows = self._conn.execute(sql, params).fetchall()
        return {r["method"]: r["cnt"] for r in rows}

    # ── 导出 ──

    def export_to_excel(self, output_path: str, project_name: str = "") -> str:
        """导出为 Excel（与模板格式一致）。"""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        wb = Workbook()
        ws = wb.active
        ws.title = "接口测试用例"

        # 表头（与模板一致）
        headers = [
            "模块", "用例编号", "接口URL", "请求方式",
            "URL参数", "表单参数", "JSON参数",
            "预期状态码", "预期返回内容", "备注",
            "提取参数", "需要参数",
        ]

        # 表头样式
        header_font = Font(bold=True, size=11)
        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font_white = Font(bold=True, size=11, color="FFFFFF")
        thin_border = Border(
            left=Side(style="thin"),
            right=Side(style="thin"),
            top=Side(style="thin"),
            bottom=Side(style="thin"),
        )

        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font_white
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            cell.border = thin_border

        # 数据行
        cases = self.list_all(project_name=project_name, limit=10000)
        for row_idx, case in enumerate(cases, 2):
            row_data = [
                case.module, case.case_no, case.full_url, case.method,
                case.url_params, case.form_params, case.json_params,
                case.expected_status, case.expected_body, case.remark,
                case.extract_params, case.required_params,
            ]
            for col_idx, value in enumerate(row_data, 1):
                cell = ws.cell(row=row_idx, column=col_idx, value=value)
                cell.border = thin_border
                cell.alignment = Alignment(vertical="top", wrap_text=True)

        # 列宽
        col_widths = [15, 20, 50, 10, 20, 20, 30, 12, 30, 20, 15, 15]
        for i, w in enumerate(col_widths, 1):
            ws.column_dimensions[chr(64 + i) if i <= 26 else "A"].width = w

        ws.auto_filter.ref = ws.dimensions
        wb.save(output_path)
        logger.info(f"[ApiCaseStore] 导出 {len(cases)} 条用例到 {output_path}")
        return output_path
