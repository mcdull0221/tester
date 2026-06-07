"""Import test cases from XMind mind maps into CaseStore.

Supports two modes:

1. **Spec mode** (default) — follows the XMind template spec:
   - Directory nodes start with ``*`` (marker stripped on import)
   - Case titles end with ``#N`` where N = 0/1/2/3 (priority)
   - Preconditions via node **notes**
   - Extra fields via node **labels** (``field_name:field_value``, comma-separated)
   - Directory notes/labels propagate to all descendant cases
   - Case node notes/labels only apply to that case
   - Steps without results are OK; one step can have multiple results (grandchildren)

2. **Legacy mode** — activated via ``--structure`` flag:
   Level-based mapping (1=module, 2=sub_function, 3=test_item, 4+=steps).
"""
from __future__ import annotations

import sys
import argparse
import re
import uuid
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase, TestStep
from src.formatters.field_mapping import IMPORT_ALIASES, xmind_num_to_priority
from src.utils.logger import setup_logger
from loguru import logger

# ── Default structure mapping (legacy mode) ─────────────────
DEFAULT_STRUCTURE = {
    1: 'module',
    2: 'sub_function',
    3: 'test_item',
    '4+': 'steps',
}


# ═══════════════════════════════════════════════════════════════
# Spec-mode helpers
# ═══════════════════════════════════════════════════════════════

def _parse_node_title(title: str) -> tuple[str, str | None, bool]:
    """Parse a node title according to spec rules 1 & 2.

    Returns:
        (clean_title, priority_str_or_None, is_directory)

    - Strips leading ``*`` marker → is_directory = True
    - Extracts trailing ``#N`` (0-3) → priority_str = "PN"
    """
    title = title.strip()
    is_directory = False
    priority_str: str | None = None

    # Rule 1: * prefix = directory marker
    if title.startswith('*'):
        is_directory = True
        title = title[1:].strip()

    # Rule 2: #N suffix = priority
    match = re.search(r'#([0-3])\s*$', title)
    if match:
        priority_str = xmind_num_to_priority(match.group(1))
        title = title[:match.start()].strip()

    return title, priority_str, is_directory


def _parse_labels(node: dict) -> dict[str, str]:
    """Parse labels from XMind node according to rule 4.

    Labels use format ``field_name:field_value`` (English colon), comma-separated.
    Maps known Chinese field names via IMPORT_ALIASES.
    Unrecognized keys are preserved as-is.
    """
    result: dict[str, str] = {}
    labels = node.get('labels', [])
    if isinstance(labels, str):
        labels = [labels]
    if not labels:
        return result

    # Labels may be a single string with comma-separated entries
    all_entries: list[str] = []
    for label in labels:
        label_str = str(label).strip()
        # Split by comma for multiple field:value pairs in one label
        for entry in re.split(r'[,，]', label_str):
            entry = entry.strip()
            if entry:
                all_entries.append(entry)

    for entry in all_entries:
        if ':' in entry:
            key, _, value = entry.partition(':')
        elif '：' in entry:
            key, _, value = entry.partition('：')
        else:
            continue
        key = key.strip()
        value = value.strip()
        if key and value:
            mapped = IMPORT_ALIASES.get(key, key)
            result[mapped] = value

    return result


def _parse_notes(node: dict) -> str:
    """Extract notes from XMind node (rule 3: preconditions)."""
    note = node.get('note', '') or node.get('notes', '')
    if isinstance(note, dict):
        note = note.get('content', '') or note.get('plain', '') or ''
    return str(note).strip()


def _is_directory_node(title: str, children: list, has_priority: bool) -> bool:
    """Determine whether a node is a directory (not a test case).

    A node is a directory if:
    - It started with ``*`` (already stripped by caller)
    - OR it has children AND no ``#N`` priority marker
    """
    if not children:
        return False
    if has_priority:
        return False
    # Has children but no priority → probably a directory
    return True


def _looks_like_step(title: str) -> bool:
    """Check if a node title looks like a test step (contains pipe separator)."""
    return ' | ' in title or '|' in title


# ═══════════════════════════════════════════════════════════════
# New spec-aware tree traversal
# ═══════════════════════════════════════════════════════════════

def _infer_cases_spec(
    node: dict,
    ctx: dict[str, Any],
    depth: int = 1,
) -> list[TestCase]:
    """Recursively traverse XMind tree using spec rules.

    ctx accumulates inherited notes and labels from ancestor directories.
    """
    cases: list[TestCase] = []
    title_raw = (node.get('title') or '').strip()
    children = node.get('topics') or node.get('children') or []

    if not title_raw:
        # Node without title — just recurse with same context
        for child in children:
            cases.extend(_infer_cases_spec(child, ctx, depth + 1))
        return cases

    # Parse title
    clean_title, priority_str, marker_is_dir = _parse_node_title(title_raw)

    # Parse node-level metadata
    node_labels = _parse_labels(node)
    node_notes = _parse_notes(node)

    # Merge with inherited context (node-level overrides inherited)
    merged_labels = dict(ctx.get('_labels', {}))
    merged_labels.update(node_labels)
    merged_notes_parts: list[str] = []
    inherited_note = ctx.get('_note', '')
    if inherited_note:
        merged_notes_parts.append(inherited_note)
    if node_notes:
        merged_notes_parts.append(node_notes)
    merged_note = '\n'.join(merged_notes_parts)

    new_ctx = dict(ctx)
    new_ctx['_labels'] = merged_labels
    new_ctx['_note'] = merged_note

    # Determine node type
    is_dir = marker_is_dir or _is_directory_node(clean_title, children, priority_str is not None)

    if is_dir:
        # ── Directory node ──
        # Update module_path context: accumulate the directory name
        current_path = ctx.get('module_path', '')
        if current_path:
            new_ctx['module_path'] = f"{current_path}/{clean_title}"
        else:
            new_ctx['module_path'] = clean_title

        logger.debug(f"  {'  ' * (depth-1)}📁 目录: {clean_title} (继承: labels={list(merged_labels.keys())}, note={bool(merged_note)})")
        for child in children:
            cases.extend(_infer_cases_spec(child, new_ctx, depth + 1))
        return cases

    # ── Case node ──
    logger.debug(f"  {'  ' * (depth-1)}📋 用例: {clean_title} (优先级={priority_str or '默认P2'})")

    # Build steps from children (rules 7)
    steps = _build_steps_from_children(children)

    # Build preconditions from merged notes
    preconditions = merged_note

    # Build extra fields from merged labels
    extra_fields: dict[str, str] = {}
    for key, value in merged_labels.items():
        extra_fields[key] = value

    # Use sub_function from module_path leaf or from context
    module_path = new_ctx.get('module_path', '')
    sub_function = extra_fields.get('sub_function', '')
    if not sub_function and module_path:
        parts = [p.strip() for p in module_path.replace('>', '/').split('/') if p.strip()]
        sub_function = parts[-1] if parts else clean_title

    case = TestCase(
        sub_function=sub_function,
        test_item=clean_title,
        priority=priority_str or extra_fields.get('priority', 'P2'),
        preconditions=preconditions,
        test_steps=steps,
        expected_result=extra_fields.get('expected_result', ''),
        actual_result=extra_fields.get('actual_result', ''),
        module_path=module_path,
        case_type=extra_fields.get('case_type', '功能测试'),
        tags=extra_fields.get('tags', ''),
        status=extra_fields.get('status', '启用'),
        source_type='XMind导入',
        review_status='待评审',
        version=extra_fields.get('version', 'v1.0'),
        remark=extra_fields.get('remark', ''),
    )
    cases.append(case)

    return cases


def _build_steps_from_children(children: list[dict]) -> list[TestStep]:
    """Build TestStep objects from case-node children (rule 7).

    - Each immediate child is a step (title = action, optionally with | data | expected)
    - If a step-child has its own children, each grandchild is a separate expected result
      (one step maps to multiple results)
    - Steps without results are valid
    """
    steps: list[TestStep] = []
    step_num = 0

    for child in children:
        child_title = (child.get('title') or '').strip()
        grandchildren = child.get('topics') or child.get('children') or []

        if not child_title:
            continue

        # Parse step title: "action | data | expected"
        parts = child_title.split(' | ', 2)
        action = parts[0].strip()
        data = parts[1].strip() if len(parts) > 1 else ""
        expected = parts[2].strip() if len(parts) > 2 else ""

        if not grandchildren:
            # Simple step (no results, or inline result)
            step_num += 1
            steps.append(TestStep(
                step=step_num,
                action=action,
                data=data,
                expected=expected,
            ))
        else:
            # Step with multiple results (grandchildren = expected results)
            for gc in grandchildren:
                gc_title = (gc.get('title') or '').strip()
                if gc_title:
                    step_num += 1
                    steps.append(TestStep(
                        step=step_num,
                        action=action,
                        data=data,
                        expected=gc_title,
                    ))

    return steps


# ═══════════════════════════════════════════════════════════════
# Legacy mode (backward compatible)
# ═══════════════════════════════════════════════════════════════

def parse_structure(struct_str: str) -> dict:
    """Parse --structure string like '1=module,2=sub_function,3=test_item,4+=steps'."""
    result: dict = {}
    for part in struct_str.split(','):
        part = part.strip()
        if '=' not in part:
            continue
        key, value = part.split('=', 1)
        key = key.strip()
        value = value.strip()
        if key.endswith('+'):
            result[key] = value
        else:
            try:
                result[int(key)] = value
            except ValueError:
                logger.warning(f"无效的层级: {key}")
    return result


def _infer_cases_legacy(
    node: dict,
    parent_context: dict,
    structure: dict,
    depth: int = 1,
) -> list[TestCase]:
    """Legacy level-based tree traversal (unchanged from old behavior)."""
    cases: list[TestCase] = []
    title = (node.get('title') or '').strip()
    children = node.get('topics') or node.get('children') or []

    # Determine this node's role
    role = structure.get(depth)
    if role is None and str(depth) + '+' in structure:
        role = structure[str(depth) + '+']
    if role is None and '4+' in structure and depth >= 4:
        role = structure['4+']

    ctx = dict(parent_context)
    if role == 'module':
        ctx['module_path'] = title
    elif role == 'sub_function':
        ctx['sub_function'] = title
    elif role == 'test_item':
        steps = []
        for child in children:
            child_title = (child.get('title') or '').strip()
            if child_title:
                parts = child_title.split(' | ', 2)
                action = parts[0].strip()
                data = parts[1].strip() if len(parts) > 1 else ""
                expected = parts[2].strip() if len(parts) > 2 else ""
                steps.append(TestStep(
                    step=len(steps) + 1,
                    action=action,
                    data=data,
                    expected=expected,
                ))
        if title:
            case = TestCase(
                sub_function=ctx.get('sub_function', ''),
                test_item=title,
                priority='P2',
                preconditions=ctx.get('preconditions', ''),
                test_steps=steps,
                expected_result='',
                module_path=ctx.get('module_path', ''),
                source_type='XMind导入',
                review_status='待评审',
            )
            cases.append(case)
    elif role == 'steps':
        pass

    for child in children:
        cases.extend(_infer_cases_legacy(child, ctx, structure, depth + 1))

    return cases


# ═══════════════════════════════════════════════════════════════
# Main import entry points
# ═══════════════════════════════════════════════════════════════

def import_xmind(
    input_path: str,
    *,
    module_path: str = "",
    structure_str: str | None = None,
    db_path: str = "data/platform.db",
) -> int:
    """Import test cases from XMind file. Returns count of imported cases.

    When ``structure_str`` is provided, uses legacy level-based mapping.
    Otherwise uses the spec-based parser (7 rules from the XMind template).
    """
    import xmindparser

    # Parse XMind
    try:
        xmind_data = xmindparser.xmind_to_dict(input_path)
    except Exception as e:
        logger.error(f"XMind 解析失败: {e}")
        return 0

    if not xmind_data:
        logger.error("XMind 文件内容为空")
        return 0

    # Normalize to list of sheets
    if isinstance(xmind_data, list):
        sheets = xmind_data
    elif isinstance(xmind_data, dict):
        sheets = [xmind_data]

    # Choose mode
    use_legacy = structure_str is not None
    if use_legacy:
        structure = parse_structure(structure_str)
        logger.info(f"使用自定义层级映射: {structure}")
    else:
        logger.info("使用 XMind 规范模式（* 目录标记, #优先级, notes/标签继承）")

    # Collect all cases
    all_cases: list[TestCase] = []
    for sheet in sheets:
        root_topic = sheet.get('topic') or sheet.get('rootTopic')
        if not root_topic:
            continue

        if use_legacy:
            initial_ctx = {'module_path': module_path} if module_path else {}
            sheet_cases = _infer_cases_legacy(root_topic, initial_ctx, structure)
        else:
            initial_ctx: dict[str, Any] = {'module_path': module_path} if module_path else {}
            sheet_cases = _infer_cases_spec(root_topic, initial_ctx)
        all_cases.extend(sheet_cases)

    if not all_cases:
        logger.warning("未从 XMind 中提取到用例")
        return 0

    logger.info(f"从 XMind 提取到 {len(all_cases)} 条潜在用例")

    # Insert into CaseStore
    store = CaseStore(db_path)

    # Apply module_path override (prepends to existing)
    if module_path:
        for c in all_cases:
            if c.module_path:
                c.module_path = f"{module_path}/{c.module_path}"
            else:
                c.module_path = module_path

    imported = 0
    for case in all_cases:
        try:
            store.insert(case)
            imported += 1
        except Exception as e:
            logger.warning(f"用例入库失败: {case.test_item[:50]} - {e}")

    store.close()
    logger.info(f"导入完成: {imported}/{len(all_cases)} 条入库")
    return imported


def main():
    parser = argparse.ArgumentParser(description="从 XMind 导入测试用例到 CaseStore")
    parser.add_argument('--input', '-i', required=True, help='XMind 文件路径 (.xmind)')
    parser.add_argument('--module', '-m', default='', help='模块路径前缀')
    parser.add_argument(
        '--structure',
        help='自定义层级映射 (如不指定则使用规范模式). '
             '例: "1=module,2=sub_function,3=test_item,4+=steps"',
    )
    parser.add_argument('--db', default='data/platform.db', help='数据库路径')

    args = parser.parse_args()
    setup_logger(level="INFO")

    count = import_xmind(
        args.input,
        module_path=args.module,
        structure_str=args.structure,
        db_path=args.db,
    )

    print(f"\n导入结果: {count} 条用例已入库")
    return 0 if count > 0 else 1


if __name__ == '__main__':
    sys.exit(main())
