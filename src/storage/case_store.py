"""Phase 1 - SQLite-backed test case storage.

Primary storage for test cases. Excel is export-only (using openpyxl).
Follows the same pattern as POKB (executescript DDL, dict row factory).
"""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from src.storage.case_model import TestCase, TestStep
from src.storage.migration import SchemaMigration
from loguru import logger


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS test_cases (
    case_id           TEXT PRIMARY KEY,
    sub_function      TEXT NOT NULL,
    test_item         TEXT NOT NULL,
    priority          TEXT NOT NULL DEFAULT 'P2',
    preconditions     TEXT NOT NULL DEFAULT '',
    test_steps        TEXT NOT NULL DEFAULT '[]',
    expected_result   TEXT NOT NULL DEFAULT '',
    actual_result     TEXT DEFAULT '',
    module_path       TEXT NOT NULL DEFAULT '',
    case_type         TEXT NOT NULL DEFAULT '功能测试',
    exec_method       TEXT NOT NULL DEFAULT '自动',
    tags              TEXT DEFAULT '[]',
    requirement_id    TEXT DEFAULT '',
    requirement_doc   TEXT DEFAULT '',
    source_type       TEXT DEFAULT '手工录入',
    source_file       TEXT DEFAULT '',
    created_by        TEXT DEFAULT '',
    created_at        TEXT NOT NULL,
    updated_at        TEXT DEFAULT '',
    reviewed_by       TEXT DEFAULT '',
    review_status     TEXT DEFAULT '待评审',
    review_comment    TEXT DEFAULT '',
    last_exec_at      TEXT DEFAULT '',
    last_exec_env     TEXT DEFAULT '',
    exec_count        INTEGER DEFAULT 0,
    pass_count        INTEGER DEFAULT 0,
    fail_count        INTEGER DEFAULT 0,
    version           TEXT DEFAULT 'v1.0',
    status            TEXT DEFAULT '启用',
    remark            TEXT DEFAULT '',
    scenario_type     TEXT DEFAULT '',
    target_url        TEXT DEFAULT '',
    exec_mode         TEXT NOT NULL DEFAULT 'dom',
    midscene_cache_id TEXT
);

CREATE INDEX IF NOT EXISTS idx_case_module ON test_cases(module_path);
CREATE INDEX IF NOT EXISTS idx_case_priority_status ON test_cases(priority, status);
CREATE INDEX IF NOT EXISTS idx_case_review ON test_cases(review_status);
CREATE INDEX IF NOT EXISTS idx_case_subfunc ON test_cases(sub_function);
"""


class CaseStore(SchemaMigration):
    """SQLite-backed test case repository."""

    _migrations = [
        (1, "baseline: test_cases table", ""),
        (2, "add scenario_type column", "ALTER TABLE test_cases ADD COLUMN scenario_type TEXT DEFAULT '';"),
        (3, "add target_url column", "ALTER TABLE test_cases ADD COLUMN target_url TEXT DEFAULT '';"),
        (4, "add exec_mode column", "ALTER TABLE test_cases ADD COLUMN exec_mode TEXT NOT NULL DEFAULT 'dom';"),
        (5, "add midscene_cache_id column", "ALTER TABLE test_cases ADD COLUMN midscene_cache_id TEXT;"),
        (6, "add api_base_url column", "ALTER TABLE test_cases ADD COLUMN api_base_url TEXT DEFAULT '';"),
        (7, "add api_auth_token column", "ALTER TABLE test_cases ADD COLUMN api_auth_token TEXT DEFAULT '';"),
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
        logger.debug(f"CaseStore 已初始化: {self.db_path}")

    # ── CRUD ──────────────────────────────────────────────

    def insert(self, case: TestCase) -> str:
        """Insert a test case. Auto-generates case_id if empty. Returns case_id."""
        if not case.case_id:
            case.case_id = self._generate_case_id()

        now = datetime.now(timezone.utc).isoformat()
        if not case.created_at:
            case.created_at = now

        d = case.to_dict()
        d['created_at'] = d.get('created_at', now)

        self._conn.execute("""
            INSERT INTO test_cases (
                case_id, sub_function, test_item, priority,
                preconditions, test_steps, expected_result, actual_result,
                module_path, case_type, exec_method, tags,
                requirement_id, requirement_doc, source_type, source_file,
                created_by, created_at, updated_at,
                reviewed_by, review_status, review_comment,
                last_exec_at, last_exec_env,
                exec_count, pass_count, fail_count,
                version, status, remark, scenario_type, target_url
            ) VALUES (
                :case_id, :sub_function, :test_item, :priority,
                :preconditions, :test_steps, :expected_result, :actual_result,
                :module_path, :case_type, :exec_method, :tags,
                :requirement_id, :requirement_doc, :source_type, :source_file,
                :created_by, :created_at, :updated_at,
                :reviewed_by, :review_status, :review_comment,
                :last_exec_at, :last_exec_env,
                :exec_count, :pass_count, :fail_count,
                :version, :status, :remark, :scenario_type, :target_url
            )
        """, {
            'case_id': d['case_id'],
            'sub_function': d['sub_function'],
            'test_item': d['test_item'],
            'priority': d['priority'],
            'preconditions': d['preconditions'],
            'test_steps': d['test_steps'],
            'expected_result': d['expected_result'],
            'actual_result': d.get('actual_result', ''),
            'module_path': d.get('module_path', ''),
            'case_type': d.get('case_type', '功能测试'),
            'exec_method': d.get('exec_method', '自动'),
            'tags': d.get('tags', '[]'),
            'requirement_id': d.get('requirement_id', ''),
            'requirement_doc': d.get('requirement_doc', ''),
            'source_type': d.get('source_type', '手工录入'),
            'source_file': d.get('source_file', ''),
            'created_by': d.get('created_by', ''),
            'created_at': d['created_at'],
            'updated_at': d.get('updated_at', ''),
            'reviewed_by': d.get('reviewed_by', ''),
            'review_status': d.get('review_status', '待评审'),
            'review_comment': d.get('review_comment', ''),
            'last_exec_at': d.get('last_exec_at', ''),
            'last_exec_env': d.get('last_exec_env', ''),
            'exec_count': d.get('exec_count', 0),
            'pass_count': d.get('pass_count', 0),
            'fail_count': d.get('fail_count', 0),
            'version': d.get('version', 'v1.0'),
            'status': d.get('status', '启用'),
            'remark': d.get('remark', ''),
            'scenario_type': d.get('scenario_type', ''),
            'target_url': d.get('target_url', ''),
        })
        self._conn.commit()
        logger.debug(f"用例已入库: {d['case_id']}")
        return d['case_id']

    def get(self, case_id: str) -> Optional[TestCase]:
        """Get a single test case by ID (includes soft-deleted for verification)."""
        row = self._conn.execute(
            "SELECT * FROM test_cases WHERE case_id = ?",
            (case_id,)
        ).fetchone()
        if not row:
            return None
        return TestCase.from_dict(dict(row))

    def get_by_module(self, module_path: str) -> list[TestCase]:
        """Get all active cases under a module path (prefix match)."""
        rows = self._conn.execute(
            "SELECT * FROM test_cases WHERE module_path LIKE ? AND status != '废弃' "
            "ORDER BY priority, case_id",
            (f"{module_path}%",)
        ).fetchall()
        return [TestCase.from_dict(dict(r)) for r in rows]

    def list_all(self, *, status: str = None, priority: str = None,
                 module_path: str = None, review_status: str = None,
                 limit: int = 100, offset: int = 0) -> list[TestCase]:
        """List cases with optional filters."""
        where = ["status != '废弃'"]
        params = []

        if status:
            where.append("status = ?")
            params.append(status)
        if priority:
            where.append("priority = ?")
            params.append(priority)
        if module_path:
            where.append("module_path LIKE ?")
            params.append(f"{module_path}%")
        if review_status:
            where.append("review_status = ?")
            params.append(review_status)

        query = f"SELECT * FROM test_cases WHERE {' AND '.join(where)} ORDER BY priority, case_id LIMIT ? OFFSET ?"
        params.extend([limit, offset])

        rows = self._conn.execute(query, params).fetchall()
        return [TestCase.from_dict(dict(r)) for r in rows]

    def update(self, case: TestCase) -> bool:
        """Update an existing test case. Returns True if found."""
        if not case.case_id:
            return False

        case.updated_at = datetime.now(timezone.utc).isoformat()
        d = case.to_dict()
        d['updated_at'] = case.updated_at

        result = self._conn.execute("""
            UPDATE test_cases SET
                sub_function = :sub_function,
                test_item = :test_item,
                priority = :priority,
                preconditions = :preconditions,
                test_steps = :test_steps,
                expected_result = :expected_result,
                actual_result = :actual_result,
                module_path = :module_path,
                case_type = :case_type,
                tags = :tags,
                status = :status,
                review_status = :review_status,
                version = :version,
                updated_at = :updated_at,
                remark = :remark,
                target_url = :target_url
            WHERE case_id = :case_id
        """, {
            'case_id': d['case_id'],
            'sub_function': d['sub_function'],
            'test_item': d['test_item'],
            'priority': d['priority'],
            'preconditions': d['preconditions'],
            'test_steps': d['test_steps'],
            'expected_result': d['expected_result'],
            'actual_result': d.get('actual_result', ''),
            'module_path': d.get('module_path', ''),
            'case_type': d.get('case_type', '功能测试'),
            'tags': d.get('tags', ''),
            'status': d.get('status', '启用'),
            'review_status': d.get('review_status', '待评审'),
            'version': d.get('version', 'v1.0'),
            'updated_at': d['updated_at'],
            'remark': d.get('remark', ''),
            'target_url': d.get('target_url', ''),
        })
        self._conn.commit()
        return result.rowcount > 0

    def update_review(self, case_id: str, review_status: str,
                      reviewer: str = "") -> bool:
        """Update review status and reviewer for a test case.

        Args:
            case_id: The case ID to update.
            review_status: New review status (评审通过/需修改/评审不通过).
            reviewer: Name of the reviewer.

        Returns:
            True if the case was found and updated.
        """
        result = self._conn.execute("""
            UPDATE test_cases
            SET review_status = ?, reviewed_by = ?, updated_at = ?
            WHERE case_id = ?
        """, (review_status, reviewer,
              datetime.now(timezone.utc).isoformat(), case_id))
        self._conn.commit()
        if result.rowcount > 0:
            logger.info(f"[CaseStore] Review {case_id}: {review_status} by {reviewer}")
        return result.rowcount > 0

    def update_actual_result(self, case_id: str, actual_result: str,
                              passed: bool) -> bool:
        """Update actual_result text only (counter handled by update_execution_stats)."""
        _ = passed  # kept for API compatibility; counters managed separately
        result = self._conn.execute("""
            UPDATE test_cases
            SET actual_result = ?
            WHERE case_id = ?
        """, (actual_result, case_id))
        self._conn.commit()
        return result.rowcount > 0

    def update_execution_stats(self, case_id: str, last_exec_at: str,
                                last_exec_env: str, passed: bool):
        """Update execution-related fields after a test run."""
        count_col = 'pass_count' if passed else 'fail_count'
        self._conn.execute(f"""
            UPDATE test_cases SET
                last_exec_at = ?,
                last_exec_env = ?,
                exec_count = exec_count + 1,
                {count_col} = {count_col} + 1
            WHERE case_id = ?
        """, (last_exec_at, last_exec_env, case_id))
        self._conn.commit()

    def delete(self, case_id: str) -> bool:
        """Soft-delete by setting status='废弃'. Returns True if found."""
        result = self._conn.execute(
            "UPDATE test_cases SET status = '废弃', updated_at = ? WHERE case_id = ?",
            (datetime.now(timezone.utc).isoformat(), case_id)
        )
        self._conn.commit()
        return result.rowcount > 0

    def batch_update_status(self, case_ids: list[str], new_status: str) -> int:
        """Batch update status for multiple cases. Returns row count affected.

        Uses a single UPDATE statement for efficiency.
        """
        if not case_ids:
            return 0
        now = datetime.now(timezone.utc).isoformat()
        placeholders = ",".join(["?"] * len(case_ids))
        result = self._conn.execute(
            f"UPDATE test_cases SET status = ?, updated_at = ? WHERE case_id IN ({placeholders})",
            (new_status, now, *case_ids),
        )
        self._conn.commit()
        logger.info(f"[CaseStore] 批量更新状态: {len(case_ids)} cases -> '{new_status}', {result.rowcount} affected")
        return result.rowcount

    def get_all_module_paths(self) -> list[str]:
        """Return all distinct module_path values (including soft-deleted cases)."""
        rows = self._conn.execute(
            "SELECT DISTINCT module_path FROM test_cases WHERE module_path != '' ORDER BY module_path"
        ).fetchall()
        return [r["module_path"] for r in rows]

    def sync_exploration_cases(self, kg_db_path: str = "data/knowledge_graph.db") -> int:
        """Sync test cases from knowledge_graph.db into platform.db.

        Deduplicates by (test_item, target_url). Returns number of new cases added.
        """
        import os
        if not os.path.exists(kg_db_path):
            return 0

        kg_conn = sqlite3.connect(kg_db_path)
        kg_conn.row_factory = sqlite3.Row
        try:
            rows = kg_conn.execute(
                "SELECT name, priority, source, page_url, steps_json, exploration_path, created_at "
                "FROM test_cases WHERE source = 'exploration' ORDER BY id"
            ).fetchall()
        except Exception:
            return 0
        finally:
            kg_conn.close()

        if not rows:
            return 0

        # Get existing (test_item, target_url) pairs to deduplicate
        existing = set()
        for r in self._conn.execute(
            "SELECT test_item, target_url FROM test_cases WHERE source_type = 'AI生成'"
        ).fetchall():
            existing.add((r["test_item"], r["target_url"]))

        added = 0
        now = datetime.now(timezone.utc).isoformat()
        for row in rows:
            name = row["name"] or ""
            page_url = row["page_url"] or ""
            if (name, page_url) in existing:
                continue

            priority = row["priority"] or "P2"
            steps_json = row["steps_json"] or "[]"
            exploration_path = row["exploration_path"] or ""
            created_at = row["created_at"] or now

            # Generate a stable case_id from exploration path + name
            case_id = f"EXP-{exploration_path[:8]}-{name[:20]}".replace(" ", "_")

            self._conn.execute("""
                INSERT OR IGNORE INTO test_cases (
                    case_id, sub_function, test_item, priority,
                    preconditions, test_steps, expected_result,
                    module_path, case_type, exec_method, tags,
                    source_type, source_file, created_by, created_at,
                    review_status, status, remark, target_url, exec_mode
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                case_id,
                name,           # sub_function
                name,           # test_item
                priority,
                f"探索路径: {exploration_path}",  # preconditions
                steps_json,     # test_steps (JSON string)
                "",             # expected_result
                "",             # module_path
                "探索用例",      # case_type
                "自动",          # exec_method
                "[]",           # tags
                "AI生成",        # source_type
                "",             # source_file
                "ExplorerAgent", # created_by
                created_at,
                "待评审",        # review_status
                "启用",          # status
                f"来自探索路径 {exploration_path}",  # remark
                page_url,       # target_url
                "dom",          # exec_mode
            ))
            existing.add((name, page_url))
            added += 1

        if added > 0:
            self._conn.commit()
            logger.info(f"[CaseSync] 从 knowledge_graph 同步 {added} 条探索用例")
        return added

    def count(self, *, status: str = None) -> int:
        """Count cases, optionally by status."""
        if status:
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM test_cases WHERE status = ?",
                (status,)
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM test_cases WHERE status != '废弃'"
            ).fetchone()
        return row['cnt'] if row else 0

    # ── Excel Export ──────────────────────────────────────

    def export_to_excel(self, output_path: str, *, template: bool = True) -> int:
        """Export all non-deleted cases to an Excel file. Returns row count.

        Args:
            output_path: Path to save the .xlsx file.
            template: If True (default), use the 10-column template format
                      matching ``docs/excel_测试用例.xlsx`` with human-readable steps.
                      If False, use the legacy 17-column full-data format.
        """
        import openpyxl
        from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
        from src.formatters.field_mapping import EXPORT_COLUMNS, EXPORT_COLUMN_WIDTHS
        from src.formatters.step_formatter import steps_to_text

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "用例库"

        # ── Choose format ──
        if template:
            headers = list(EXPORT_COLUMNS)
            widths = list(EXPORT_COLUMN_WIDTHS)
        else:
            headers = [
                "用例编号", "子功能", "测试项", "优先级", "前置条件",
                "测试步骤及数据", "预期结果", "实际测试结果",
                "模块路径", "用例类型", "执行方式", "标签",
                "评审状态", "用例状态", "版本", "来源类型", "备注"
            ]
            widths = [22, 16, 36, 8, 24, 50, 30, 30, 20, 10, 10, 18, 10, 8, 8, 10, 20]

        header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
        header_font_white = Font(bold=True, size=11, color="FFFFFF")
        thin_border = Border(
            left=Side(style='thin'), right=Side(style='thin'),
            top=Side(style='thin'), bottom=Side(style='thin')
        )

        for col, h in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.font = header_font_white
            cell.fill = header_fill
            cell.alignment = Alignment(horizontal='center', vertical='center')
            cell.border = thin_border

        # Data rows
        rows = self._conn.execute(
            "SELECT * FROM test_cases WHERE status != '废弃' ORDER BY priority, case_id"
        ).fetchall()

        wrap_align = Alignment(vertical='top', wrap_text=True)

        for r_idx, row in enumerate(rows, 2):
            d = dict(row)

            if template:
                # Build steps from stored JSON (TestStep objects)
                raw_steps = d.get('test_steps', '[]')
                try:
                    import json as _json
                    steps_data = _json.loads(raw_steps)
                    from src.storage.case_model import TestStep
                    _steps = [
                        TestStep(
                            step=s.get('step', i + 1),
                            action=s.get('action', ''),
                            data=s.get('data', ''),
                            expected=s.get('expected', ''),
                            selector_hint=s.get('selector_hint', ''),
                            primary_selector=s.get('primary_selector', ''),
                            fallback_selectors=s.get('fallback_selectors', ''),
                            element_type=s.get('element_type', ''),
                            action_type=s.get('action_type', ''),
                        )
                        for i, s in enumerate(steps_data)
                    ]
                    steps_text = steps_to_text(_steps)
                except (ValueError, TypeError):
                    steps_text = raw_steps

                values = [
                    d.get('case_id', ''),
                    d.get('module_path', ''),
                    d.get('test_item', ''),
                    d.get('preconditions', ''),
                    steps_text,
                    d.get('expected_result', ''),
                    d.get('priority', ''),
                    d.get('case_type', ''),
                    d.get('remark', ''),
                    d.get('actual_result', ''),
                ]
            else:
                values = [
                    d['case_id'], d['sub_function'], d['test_item'], d['priority'],
                    d['preconditions'], d['test_steps'], d['expected_result'],
                    d.get('actual_result', ''),
                    d.get('module_path', ''), d.get('case_type', ''),
                    d.get('exec_method', ''), d.get('tags', ''),
                    d.get('review_status', ''), d.get('status', ''),
                    d.get('version', ''), d.get('source_type', ''),
                    d.get('remark', ''),
                ]

            for c_idx, v in enumerate(values, 1):
                cell = ws.cell(row=r_idx, column=c_idx, value=v)
                cell.alignment = wrap_align
                cell.border = thin_border

        # Column widths
        for col, w in enumerate(widths, 1):
            ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = w

        # Auto-filter
        ws.auto_filter.ref = ws.dimensions

        Path(output_path).parent.mkdir(parents=True, exist_ok=True)
        wb.save(output_path)
        logger.info(f"Excel 已导出: {output_path} ({len(rows)} 条用例)")
        return len(rows)

    # ── Helpers ───────────────────────────────────────────

    def _generate_case_id(self) -> str:
        """Generate next case_id: TC-{YYYYMMDD}-{NNNN}."""
        today = datetime.now(timezone.utc).strftime('%Y%m%d')
        row = self._conn.execute(
            "SELECT case_id FROM test_cases WHERE case_id LIKE ? ORDER BY case_id DESC LIMIT 1",
            (f"TC-{today}-%",)
        ).fetchone()

        if row:
            last_num = int(row['case_id'].split('-')[-1])
            next_num = last_num + 1
        else:
            next_num = 1

        return f"TC-{today}-{next_num:04d}"

    def close(self):
        """Close the database connection."""
        self._conn.close()
