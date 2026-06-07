"""Executions page — execution history with filtering."""

import streamlit as st
import pandas as pd

from src.ui.components import section_header, status_badge


def show():
    st.title("▶️ 执行历史")

    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    from src.storage.execution_store import ExecutionStore
    store = ExecutionStore(db_path)

    try:
        # ── Filters ─────────────────────────────────────
        col1, col2, col3 = st.columns(3)
        with col1:
            result_filter = st.selectbox(
                "结果", ["全部", "通过", "失败", "跳过", "错误"], key="exec_result"
            )
        with col2:
            days = st.slider("天数", 1, 30, 7)
        with col3:
            search = st.text_input("搜索用例ID", placeholder="TC-xxx...")

        # ── Stats ────────────────────────────────────────
        stats = store.get_statistics(days=days)
        cols = st.columns(4)
        cols[0].metric("总执行", stats["total"])
        cols[1].metric("通过率", f"{stats['pass_rate']:.1f}%")
        cols[2].metric("平均耗时", f"{stats.get('avg_duration_ms', 0)}ms")
        cols[3].metric("失败/错误", stats.get("failed", 0) + stats.get("errors", 0))

        # ── Load Records ─────────────────────────────────
        records = store.list_recent(limit=100, days=days)

        if result_filter != "全部":
            records = [r for r in records if r.get("exec_result", "") == result_filter]
        if search:
            records = [r for r in records if search.lower() in str(r.get("case_id", "")).lower()]

        section_header(f"共 {len(records)} 条记录 (近{days}天)")

        if not records:
            st.info("暂无执行记录")
            return

        # ── Table ────────────────────────────────────────
        df_data = []
        for r in records:
            df_data.append({
                "执行ID": r.get("exec_id", ""),
                "用例ID": r.get("case_id", ""),
                "结果": status_badge(r.get("exec_result", "")),
                "耗时(ms)": r.get("exec_duration_ms", 0),
                "执行环境": r.get("exec_env", ""),
                "执行时间": str(r.get("exec_at", ""))[:19],
            })

        df = pd.DataFrame(df_data)
        st.dataframe(df, use_container_width=True, hide_index=True)

        # ── Detail ───────────────────────────────────────
        selected = st.selectbox(
            "查看执行详情",
            [""] + [r.get("exec_id", "") for r in records],
            key="exec_detail",
        )
        if selected:
            record = store.get(selected)
            if record:
                with st.expander(f"执行详情: {selected}", expanded=True):
                    st.json({
                        "执行ID": record.get("exec_id"),
                        "用例ID": record.get("case_id"),
                        "结果": record.get("exec_result"),
                        "失败原因": record.get("fail_reason", ""),
                        "耗时": f"{record.get('exec_duration_ms', 0)}ms",
                        "环境": record.get("exec_env"),
                        "时间": str(record.get("exec_at", "")),
                        "会话": record.get("session_id"),
                    })

    finally:
        store.close()
