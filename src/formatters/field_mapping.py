"""Field name mapping — Chinese template columns ↔ TestCase attributes.

Central registry consumed by import/export scripts and UI display logic.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.storage.case_model import TestCase


# ── Template 10-column map ─────────────────────────────────────

TEMPLATE_MAP: dict[str, str] = {
    "用例编号": "case_id",
    "所属模块": "module_path",
    "测试标题": "test_item",
    "前置条件": "preconditions",
    "测试步骤": "test_steps",
    "预期结果": "expected_result",
    "目标地址": "target_url",
    "优先级": "priority",
    "测试类型": "case_type",
    "备注": "remark",
    "测试结果": "actual_result",
}

# ── Import aliases (template names + legacy names) ─────────────

IMPORT_ALIASES: dict[str, str] = {
    **TEMPLATE_MAP,
    # Legacy aliases from old DEFAULT_MAPPING
    "子功能": "sub_function",
    "测试项": "test_item",            # same target as 测试标题
    "测试优先级": "priority",
    "测试步骤及数据": "test_steps",
    "实际测试结果": "actual_result",
    "模块路径": "module_path",
    "用例类型": "case_type",
    "标签": "tags",
    "用例状态": "status",
    "来源类型": "source_type",
    "版本": "version",
    "目标URL": "target_url",
    # Variant column names found in actual Excel files
    "功能模块": "module_path",         # variant of 所属模块
    "用例标题": "test_item",           # variant of 测试标题
}

# ── Export column order (matching the Excel template) ──────────

EXPORT_COLUMNS: list[str] = [
    "用例编号",
    "所属模块",
    "测试标题",
    "前置条件",
    "测试步骤",
    "预期结果",
    "目标地址",
    "优先级",
    "测试类型",
    "备注",
    "测试结果",
]

# Column widths for Excel export (character-width estimates)
EXPORT_COLUMN_WIDTHS: list[int] = [22, 20, 36, 24, 50, 30, 30, 8, 10, 20, 16]


# ── Helper functions ───────────────────────────────────────────


def _get_attr(obj: Any, name: str, default: Any = "") -> Any:
    """Safe attribute access for both dataclass objects and dicts."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def build_export_row(case: TestCase) -> list[str]:
    """Extract values from a TestCase in EXPORT_COLUMNS order.

    Steps are rendered as human-readable text via ``steps_to_text()``.
    """
    from src.formatters.step_formatter import steps_to_text

    field_values: dict[str, str] = {
        "用例编号": _get_attr(case, "case_id", ""),
        "所属模块": _get_attr(case, "module_path", ""),
        "测试标题": _get_attr(case, "test_item", ""),
        "前置条件": _get_attr(case, "preconditions", ""),
        "测试步骤": steps_to_text(_get_attr(case, "test_steps", [])),
        "预期结果": _get_attr(case, "expected_result", ""),
        "目标地址": _get_attr(case, "target_url", ""),
        "优先级": _get_attr(case, "priority", ""),
        "测试类型": _get_attr(case, "case_type", ""),
        "备注": _get_attr(case, "remark", ""),
        "测试结果": _get_attr(case, "actual_result", ""),
    }
    return [field_values.get(col, "") for col in EXPORT_COLUMNS]


def map_import_row(row_dict: dict[str, str]) -> dict[str, str]:
    """Convert an Excel row dict from Chinese column names to TestCase field names.

    Uses IMPORT_ALIASES for mapping. Unknown columns are silently dropped.
    """
    result: dict[str, str] = {}
    for col_name, value in row_dict.items():
        field = IMPORT_ALIASES.get(col_name)
        if field:
            # Deduplicate: if field already mapped, prefer non-empty value
            if field in result and result[field] and (not value or value == result[field]):
                continue
            result[field] = value
    return result


def priority_to_xmind_num(priority: str) -> str:
    """Convert P0-P3 priority to XMind suffix number.

    >>> priority_to_xmind_num("P0")
    '0'
    >>> priority_to_xmind_num("")
    ''
    """
    mapping = {"P0": "0", "P1": "1", "P2": "2", "P3": "3"}
    return mapping.get(priority.upper() if priority else "", "")


def xmind_num_to_priority(num: str) -> str:
    """Convert XMind suffix number to P0-P3 priority.

    >>> xmind_num_to_priority("0")
    'P0'
    >>> xmind_num_to_priority("")
    'P2'
    """
    mapping = {"0": "P0", "1": "P1", "2": "P2", "3": "P3"}
    return mapping.get(num.strip(), "P2")
