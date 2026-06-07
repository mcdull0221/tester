"""Export test cases from CaseStore to XMind (.xmind) files.

Follows the XMind template spec:
- Directory nodes prefixed with ``*``
- Case titles suffixed with ``#N`` (priority 0-3)
- Preconditions written as node notes
- Extra fields written as node labels (``field_name:field_value``)
- Steps as case-node children; expected results as grandchildren

XMind format: ZIP archive containing ``content.json`` + ``metadata.json`` + ``manifest.json``.
No external dependencies beyond the Python stdlib.
"""

from __future__ import annotations

import sys
import json
import argparse
import uuid
import zipfile
import io
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.storage.case_store import CaseStore
from src.formatters.field_mapping import priority_to_xmind_num
from src.utils.logger import setup_logger
from loguru import logger

# ── Simple ID generator ──────────────────────────────────────


def _uid() -> str:
    """Generate a short unique ID for XMind nodes."""
    return uuid.uuid4().hex[:8]


# ── Tree builder ─────────────────────────────────────────────


def _build_xmind_tree(cases: list[dict]) -> dict:
    """Build XMind JSON tree from test case dicts.

    Module paths are split by ``>`` to create directory hierarchy.
    Case nodes get ``#N`` suffix and step children.
    """
    root_id = _uid()
    root_title = "测试用例"

    # Step 1: Build a prefix tree from module_path
    # Tree structure: {segment: {"_cases": [], "children": {segment: ...}}}
    tree: dict[str, dict] = {"_cases": [], "_dir_id": _uid()}

    for case in cases:
        module_path = (case.get('module_path') or '').strip()
        segments = [s.strip() for s in module_path.replace('>', '/').split('/') if s.strip()]

        current = tree
        for seg in segments:
            if seg not in current:
                current[seg] = {"_cases": [], "_dir_id": _uid()}
            current = current[seg]
        current["_cases"].append(case)

    # Step 2: Recursively build XMind nodes
    def build_node(name: str, subtree: dict, depth: int) -> dict:
        node_id = subtree.get("_dir_id", _uid())
        is_root = (depth == 0)

        if is_root:
            title = name
            labels = None
            notes = None
        elif subtree["_cases"]:
            # This is a leaf directory (has cases directly in it)
            title = f"* {name}"
            labels = None
            notes = None
        else:
            # Intermediate directory
            title = f"* {name}"
            labels = None
            notes = None

        # Build children
        attached_children: list[dict] = []

        # First, subdirectories
        for key in sorted(subtree.keys()):
            if key.startswith('_'):
                continue
            attached_children.append(build_node(key, subtree[key], depth + 1))

        # Then, cases in this directory
        for case in subtree["_cases"]:
            attached_children.append(_build_case_node(case))

        result: dict = {
            "id": node_id,
            "title": title,
        }
        if labels:
            result["labels"] = labels
        if notes:
            result["notes"] = {"plain": {"content": notes}}

        if attached_children:
            result["children"] = {"attached": attached_children}

        return result

    root_node = build_node(root_title, tree, 0)
    # Ensure root has children
    if "children" not in root_node:
        root_node["children"] = {"attached": []}

    return {
        "id": _uid(),
        "title": "Central Topic",
        "rootTopic": root_node,
    }


def _build_case_node(case: dict) -> dict:
    """Build a single XMind case node from a TestCase dict."""
    node_id = _uid()
    test_item = case.get('test_item', '')
    priority = case.get('priority', 'P2')
    priority_num = priority_to_xmind_num(priority)
    preconditions = case.get('preconditions', '')

    # Title: test_item + #N priority suffix
    title = f"{test_item}#{priority_num}" if priority_num else test_item

    # Labels: extra fields not in the standard template columns
    labels: list[str] = []
    extra_fields = {
        "case_type": case.get('case_type', ''),
        "remark": case.get('remark', ''),
        "actual_result": case.get('actual_result', ''),
        "case_id": case.get('case_id', ''),
    }
    for key, value in extra_fields.items():
        if value:
            labels.append(f"{key}:{value}")

    # Notes: preconditions
    notes = None
    if preconditions:
        notes = {"plain": {"content": preconditions}}

    # Step children
    steps = case.get('test_steps', [])
    if isinstance(steps, str):
        try:
            steps = json.loads(steps)
        except (json.JSONDecodeError, TypeError):
            steps = []

    step_nodes: list[dict] = []
    for s in steps:
        if isinstance(s, dict):
            action = s.get('action', '')
            data = s.get('data', '')
            expected = s.get('expected', '')
        else:
            action = getattr(s, 'action', '')
            data = getattr(s, 'data', '')
            expected = getattr(s, 'expected', '')

        # Step title: "action | data" or just "action"
        step_title = action
        if data:
            step_title = f"{action} | {data}"

        step_node: dict = {
            "id": _uid(),
            "title": step_title,
        }

        # Expected results as grandchildren
        if expected:
            # Support multiple expected results separated by newline
            expected_items = [e.strip() for e in expected.split('\n') if e.strip()]
            if len(expected_items) == 1:
                # Single result — could be inline or child
                step_node["title"] = f"{step_title} | {expected_items[0]}"
            else:
                step_node["children"] = {
                    "attached": [
                        {"id": _uid(), "title": e} for e in expected_items
                    ]
                }

        step_nodes.append(step_node)

    node: dict = {
        "id": node_id,
        "title": title,
    }
    if labels:
        node["labels"] = labels
    if notes:
        node["notes"] = notes
    if step_nodes:
        node["children"] = {"attached": step_nodes}

    return node


# ── Export function ──────────────────────────────────────────


def export_xmind(
    output_path: str,
    *,
    module_path: str = "",
    db_path: str = "data/platform.db",
) -> int:
    """Export test cases to an XMind file. Returns count of exported cases.

    Args:
        output_path: Path for the .xmind file.
        module_path: Optional module path prefix filter.
        db_path: Path to the SQLite database.
    """
    store = CaseStore(db_path)

    # Fetch cases
    if module_path:
        cases = store.get_by_module(module_path)
    else:
        cases = store.list_all()

    # Filter out deleted cases and convert to dicts
    case_dicts = [c.to_dict() for c in cases if getattr(c, 'status', '') != '废弃']

    if not case_dicts:
        logger.warning("没有可导出的用例")
        store.close()
        return 0

    logger.info(f"准备导出 {len(case_dicts)} 条用例")

    # Build tree
    xmind_root = _build_xmind_tree(case_dicts)

    # Build content.json
    content_json = json.dumps([xmind_root], ensure_ascii=False, indent=2)

    # Build metadata.json
    metadata = {
        "creator": {"name": "智能体自动化测试平台", "version": "1.0"},
        "created": "",
    }
    metadata_json = json.dumps(metadata, ensure_ascii=False, indent=2)

    # Build manifest.json
    manifest = {
        "file-entries": [
            {"full-path": "content.json", "media-type": ""},
            {"full-path": "metadata.json", "media-type": ""},
        ]
    }
    manifest_json = json.dumps(manifest, ensure_ascii=False, indent=2)

    # Write ZIP
    out_path = Path(output_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(str(out_path), 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('content.json', content_json)
        zf.writestr('metadata.json', metadata_json)
        zf.writestr('manifest.json', manifest_json)

    store.close()
    logger.info(f"XMind 已导出: {output_path} ({len(case_dicts)} 条用例)")
    return len(case_dicts)


# ── CLI ─────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(description="导出测试用例为 XMind 文件")
    parser.add_argument('--output', '-o', required=True, help='输出 XMind 文件路径')
    parser.add_argument('--module', '-m', default='', help='按模块路径筛选')
    parser.add_argument('--db', default='data/platform.db', help='数据库路径')

    args = parser.parse_args()
    setup_logger(level="INFO")

    count = export_xmind(
        args.output,
        module_path=args.module,
        db_path=args.db,
    )

    print(f"\n导出结果: {count} 条用例 → {args.output}")
    return 0 if count > 0 else 1


if __name__ == '__main__':
    sys.exit(main())
