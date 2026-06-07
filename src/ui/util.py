"""Shared Web UI utilities — store helpers, error wrappers, shared functions."""
from __future__ import annotations

from typing import Optional, Any
import json
import streamlit as st
import pandas as pd


def _attr(obj: Any, name: str, default: Any = "") -> Any:
    """Safe attribute access for both dataclass objects and dicts."""
    if hasattr(obj, name):
        return getattr(obj, name, default)
    if isinstance(obj, dict):
        return obj.get(name, default)
    return default


def create_defect_for_failure(
    defect_store,
    case,
    exec_id: str,
    result,
    prefix: str = "[自动]",
) -> Optional[str]:
    """Create a defect record for a failed execution.

    Shared between CLI commands and Web UI pages. Handles both
    TestCase objects and dict-like case representations.

    Args:
        defect_store: DefectStore instance.
        case: TestCase object or dict with case_id, test_item, priority, module_path.
        exec_id: The execution record ID.
        result: ExecutionResult object or dict with result, fail_reason,
                step_results, self_heal_events.
        prefix: Label prefix for the defect title.

    Returns:
        The created bug_id, or None on failure.
    """
    # Handle both TestCase objects and dicts
    case_id = getattr(case, "case_id", "") or (case.get("case_id", "") if isinstance(case, dict) else "")
    test_item = getattr(case, "test_item", "") or (case.get("test_item", "") if isinstance(case, dict) else "")
    priority = getattr(case, "priority", "P1") or (case.get("priority", "P1") if isinstance(case, dict) else "P1")
    module_path = getattr(case, "module_path", "") or (case.get("module_path", "") if isinstance(case, dict) else "")

    # Handle both ExecutionResult objects and dicts
    if hasattr(result, "result"):
        result_str = result.result
        fail_reason = getattr(result, "fail_reason", "")
        step_count = len(getattr(result, "step_results", []))
        heal_events = getattr(result, "self_heal_events", 0)
    elif isinstance(result, dict):
        result_str = result.get("exec_result", result.get("result", "错误"))
        fail_reason = result.get("fail_reason", "")
        step_results = result.get("step_results", [])
        step_count = len(step_results) if isinstance(step_results, list) else 0
        heal_events = result.get("self_heal_events", 0)
    else:
        result_str = "错误"
        fail_reason = str(result)
        step_count = 0
        heal_events = 0

    severity = "一般" if result_str == "失败" else "严重"

    try:
        bug_id = defect_store.insert(
            bug_title=f"{prefix} {case_id} 执行失败: {test_item[:60]}",
            severity=severity,
            priority=priority,
            description=(
                f"执行ID: {exec_id}\n"
                f"失败原因: {fail_reason}\n"
                f"步骤: {step_count}步, 自愈触发: {heal_events}次"
            ),
            case_id=case_id,
            exec_id=exec_id,
            module_path=module_path,
        )
        return bug_id
    except Exception:
        return None


def safe_store_call(fn, *args, **kwargs) -> Any:
    """Wrap store calls with graceful error handling for Web UI.

    Returns None on failure instead of raising, so pages can show
    fallback UI instead of crashing.
    """
    try:
        return fn(*args, **kwargs)
    except Exception:
        return None


def render_case_detail(case, expanded: bool = True) -> None:
    """Render a single test case in structured format.

    Displays:
    - Metadata cards (2×3 grid): priority, status, module_path, case_type, review, version
    - Preconditions callout (st.info)
    - Steps table (st.dataframe): 步骤 | 操作 | 测试数据 | 预期结果
    - Expected result (st.success)
    - More info expander: case_id, sub_function, actual_result, remark
    """
    case_id = _attr(case, "case_id", "")
    test_item = _attr(case, "test_item", "")
    title = f"{case_id}  {test_item}" if test_item else case_id

    with st.expander(title, expanded=expanded):
        # ── Metadata grid ──
        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(f"**优先级:** {_attr(case, 'priority', '-')}")
            st.markdown(f"**状态:** {_attr(case, 'status', '-')}")
        with c2:
            st.markdown(f"**所属模块:** {_attr(case, 'module_path', '-')}")
            st.markdown(f"**测试类型:** {_attr(case, 'case_type', '-')}")
        with c3:
            st.markdown(f"**评审状态:** {_attr(case, 'review_status', '-')}")
            st.markdown(f"**版本:** {_attr(case, 'version', '-')}")

        # ── Preconditions ──
        precond = _attr(case, "preconditions", "")
        if precond:
            st.markdown("**前置条件:**")
            st.info(precond)

        # ── Steps table ──
        steps = _attr(case, "test_steps", None)
        if steps is not None:
            # Normalize: could be JSON string, list of dicts, or list of TestStep objects
            if isinstance(steps, str):
                try:
                    steps = json.loads(steps)
                except (json.JSONDecodeError, TypeError):
                    steps = []
            if steps:
                st.markdown("**测试步骤:**")
                steps_data = []
                for i, s in enumerate(steps):
                    if isinstance(s, dict):
                        steps_data.append({
                            "步骤": s.get("step", i + 1),
                            "操作": s.get("action", ""),
                            "测试数据": s.get("data", "") or "-",
                            "预期结果": s.get("expected", "") or "-",
                        })
                    elif hasattr(s, "step"):
                        steps_data.append({
                            "步骤": s.step,
                            "操作": getattr(s, "action", ""),
                            "测试数据": getattr(s, "data", "") or "-",
                            "预期结果": getattr(s, "expected", "") or "-",
                        })
                if steps_data:
                    steps_df = pd.DataFrame(steps_data)
                    st.dataframe(
                        steps_df,
                        use_container_width=True,
                        hide_index=True,
                        column_config={
                            "步骤": st.column_config.NumberColumn(width="small"),
                            "操作": st.column_config.TextColumn(width="large"),
                            "测试数据": st.column_config.TextColumn(width="medium"),
                            "预期结果": st.column_config.TextColumn(width="large"),
                        },
                    )

        # ── Expected result ──
        expected = _attr(case, "expected_result", "")
        if expected:
            st.markdown("**预期结果:**")
            st.success(expected)

        # ── More info ──
        with st.expander("更多信息"):
            st.markdown(f"**用例编号:** {case_id}")
            st.markdown(f"**子功能:** {_attr(case, 'sub_function', '-')}")
            st.markdown(f"**实际结果:** {_attr(case, 'actual_result', '-') or '-'}")
            st.markdown(f"**备注:** {_attr(case, 'remark', '-') or '-'}")
            st.markdown(f"**标签:** {_attr(case, 'tags', '-') or '-'}")
            st.markdown(f"**来源:** {_attr(case, 'source_type', '-')}")


# ── Shared Module Tree Filter ──────────────────────────────────

def build_module_tree(store) -> dict:
    """Extract all module_path values, split by '/', build nested dict tree.

    Usable across pages that need hierarchical module filtering.
    """
    paths = store.get_all_module_paths() if hasattr(store, 'get_all_module_paths') else []
    if not paths and hasattr(store, '_conn'):
        rows = store._conn.execute(
            "SELECT DISTINCT module_path FROM test_cases WHERE module_path != '' ORDER BY module_path"
        ).fetchall()
        paths = [r[0] if isinstance(r, tuple) else r["module_path"] for r in rows]
    tree: dict = {}
    for p in paths:
        parts = [x.strip() for x in p.split("/") if x.strip()]
        if not parts:
            continue
        cursor = tree
        for part in parts:
            if part not in cursor:
                cursor[part] = {}
            cursor = cursor[part]
    return tree


def _flatten_tree(tree: dict, prefix: str = "") -> list[str]:
    """Flatten nested tree into sorted list of full paths."""
    result = []
    for key in sorted(tree.keys()):
        full = f"{prefix}/{key}" if prefix else key
        result.append(full)
        if tree[key]:
            result.extend(_flatten_tree(tree[key], full))
    return result


def render_module_filter(store, key_prefix: str, *,
                         label: str = "模块筛选",
                         default_all: bool = True) -> str:
    """Render a hierarchical module filter as a cascading flat selectbox.

    Returns the selected full module path (e.g. "项目名/模块一") or "" for all.
    """
    import streamlit as st
    tree = build_module_tree(store)
    all_paths = _flatten_tree(tree)
    options = (["(全部)"] if default_all else []) + all_paths
    choice = st.selectbox(label, options, key=f"{key_prefix}_module_filter")
    if choice == "(全部)" or not choice:
        return ""
    return choice
