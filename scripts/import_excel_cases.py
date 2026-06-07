"""Import test cases from Excel files into CaseStore.

Supports:
- Auto column mapping with optional JSON override
- Template-format Excel files (docs/excel_测试用例.xlsx)
- Legacy-format Excel files (old column names)
- JSON-formatted test steps
- Multi-line text test steps (basic parsing)
- Human-readable step text (步骤N: action | 数据: data | 期望: expected)
"""
import sys
import json
import argparse
from pathlib import Path
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase, TestStep
from src.formatters.field_mapping import IMPORT_ALIASES
from src.formatters.step_formatter import text_to_steps
from src.utils.logger import setup_logger
from loguru import logger

# ── Legacy mapping kept for backward compatibility with --mapping files ──
DEFAULT_MAPPING = IMPORT_ALIASES

# Required columns are now flexible: sub_function can be inferred from module_path
REQUIRED_COLUMNS = ['test_item', 'test_steps']


def load_mapping(path: str) -> dict:
    """Load column mapping from JSON file."""
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def detect_mapping(headers: list[str], data_rows: list = None) -> dict:
    """Auto-detect column mapping from Excel headers.

    Uses IMPORT_ALIASES from src.formatters.field_mapping which covers both
    template column names (测试标题, 所属模块) and legacy names (测试项, 模块路径).

    When two columns map to the same field (e.g. 测试标题 and 测试项 both →
    test_item), prefers the one with non-empty data in the first data row.
    """
    mapping: dict[str, tuple[int, str]] = {}
    for i, h in enumerate(headers):
        h_clean = h.strip()
        if h_clean in IMPORT_ALIASES:
            mapping[h_clean] = (i, IMPORT_ALIASES[h_clean])

    # Collision resolution: if two headers map to the same field,
    # prefer the one with non-empty data in the first data row
    if data_rows and len(data_rows) > 0:
        field_to_headers: dict[str, list[str]] = {}
        for excel_col, (col_idx, field_name) in mapping.items():
            field_to_headers.setdefault(field_name, []).append(excel_col)

        first_row = data_rows[0]
        for field_name, cols in field_to_headers.items():
            if len(cols) > 1:
                # Find the column with data in the first row
                best_col = None
                for col in cols:
                    col_idx = mapping[col][0]
                    value = first_row[col_idx] if col_idx < len(first_row) else None
                    if value is not None and str(value).strip():
                        best_col = col
                        break
                # Remove others from mapping
                if best_col:
                    for col in cols:
                        if col != best_col:
                            del mapping[col]

    return mapping


def parse_test_steps(raw: str) -> list[TestStep]:
    """Parse test steps from JSON string, human-readable text, or legacy multi-line text.

    Delegates to ``text_to_steps()`` from src.formatters which handles all formats.
    """
    return text_to_steps(raw)


def import_excel(input_path: str, *, sheet_name: str = None,
                 module_path: str = "", mapping_file: str = None,
                 db_path: str = "data/platform.db") -> int:
    """Import test cases from Excel. Returns count of imported cases."""
    import openpyxl

    wb = openpyxl.load_workbook(input_path, read_only=True, data_only=True)
    ws = wb[sheet_name] if sheet_name else wb.active
    logger.info(f"读取 Excel: {input_path} [Sheet: {ws.title}]")

    # Read headers
    rows = list(ws.iter_rows(min_row=1, values_only=True))
    wb.close()
    if not rows:
        logger.error("Excel 文件为空")
        return 0

    headers = [str(h).strip() if h else "" for h in rows[0]]
    data_rows = rows[1:] if len(rows) > 1 else []

    # Build mapping
    if mapping_file:
        col_map = load_mapping(mapping_file)
        mapping = {}
        for excel_col, field in col_map.items():
            if excel_col in headers:
                mapping[excel_col] = (headers.index(excel_col), field)
    else:
        mapping = detect_mapping(headers, data_rows)

    if not mapping:
        logger.error("无法识别任何列映射，请检查 Excel 表头或使用 --mapping")
        logger.info(f"  可用表头: {headers}")
        return 0

    # Check required columns (flexible validation)
    mapped_fields = {v[1] for v in mapping.values()}
    missing = [c for c in REQUIRED_COLUMNS if c not in mapped_fields]
    if missing:
        logger.error(f"缺少必填列映射: {missing}")
        logger.info(f"已识别的列映射: {mapped_fields}")
        return 0

    logger.info(f"列映射: {len(mapping)} 列已识别")

    # Import rows
    store = CaseStore(db_path)
    imported = 0
    skipped = 0

    for row_idx, row in enumerate(data_rows, 2):
        try:
            # Build field dict from mapping
            fields: dict[str, str] = {}
            for excel_col, (col_idx, field_name) in mapping.items():
                value = row[col_idx] if col_idx < len(row) else ""
                if value is None:
                    value = ""
                # Deduplicate: prefer non-empty value when collision already resolved
                existing = fields.get(field_name, "")
                new_val = str(value).strip()
                if field_name in fields and existing and not new_val:
                    continue
                fields[field_name] = new_val

            # Parse test steps
            raw_steps = fields.get('test_steps', '')
            steps = parse_test_steps(raw_steps)

            # Infer sub_function from module_path if not provided
            sub_function = fields.get('sub_function', '')
            resolved_module_path = fields.get('module_path', module_path)
            # Normalize: replace ">" with "/" for hierarchical module paths
            resolved_module_path = resolved_module_path.replace(' > ', '/').replace('>', '/').strip()
            if not sub_function and resolved_module_path:
                # Use the leaf segment of module_path
                parts = [p.strip() for p in resolved_module_path.replace('>', '/').split('/') if p.strip()]
                sub_function = parts[-1] if parts else resolved_module_path

            # Validate: at minimum we need a test item
            test_item = fields.get('test_item', '')
            if not test_item:
                logger.warning(f"第{row_idx}行: 缺少测试标题/测试项，跳过")
                skipped += 1
                continue

            # Create and insert
            case = TestCase(
                case_id=fields.get('case_id', ''),
                sub_function=sub_function,
                test_item=test_item,
                priority=fields.get('priority', 'P2'),
                preconditions=fields.get('preconditions', ''),
                test_steps=steps,
                expected_result=fields.get('expected_result', ''),
                actual_result=fields.get('actual_result', ''),
                module_path=resolved_module_path,
                case_type=fields.get('case_type', '功能测试'),
                tags=fields.get('tags', ''),
                status=fields.get('status', '启用'),
                source_type='Excel导入',
                source_file=str(Path(input_path).name),
                review_status='待评审',
                version=fields.get('version', 'v1.0'),
                remark=fields.get('remark', ''),
            )

            store.insert(case)
            imported += 1
            logger.debug(f"  ✓ 第{row_idx}行: {case.case_id}")

        except Exception as e:
            logger.warning(f"第{row_idx}行导入失败: {e}")
            skipped += 1

    store.close()
    logger.info(f"导入完成: {imported} 条成功, {skipped} 条跳过")
    return imported


def main():
    parser = argparse.ArgumentParser(description="从 Excel 导入测试用例到 CaseStore")
    parser.add_argument('--input', '-i', required=True, help='Excel 文件路径')
    parser.add_argument('--sheet', '-s', help='Sheet 名称 (默认第一个)')
    parser.add_argument('--module', '-m', default='', help='模块路径前缀')
    parser.add_argument('--mapping', help='列映射 JSON 文件')
    parser.add_argument('--db', default='data/platform.db', help='数据库路径')

    args = parser.parse_args()
    setup_logger(level="INFO")

    count = import_excel(
        args.input,
        sheet_name=args.sheet,
        module_path=args.module,
        mapping_file=args.mapping,
        db_path=args.db,
    )

    print(f"\n导入结果: {count} 条用例已入库")
    return 0 if count > 0 else 1


if __name__ == '__main__':
    sys.exit(main())
