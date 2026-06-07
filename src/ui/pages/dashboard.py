"""Dashboard page — execution stats, charts, and recent defects with drill-down."""

import streamlit as st
from datetime import datetime

from src.ui.components import kpi_row, section_header, status_badge


def show():
    st.title("📊 仪表板")

    # ── Load Data ────────────────────────────────────────
    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    from src.storage.case_store import CaseStore
    from src.storage.execution_store import ExecutionStore
    from src.storage.defect_store import DefectStore
    from src.storage.plan_store import PlanStore

    case_store = CaseStore(db_path)
    exec_store = ExecutionStore(db_path)
    defect_store = DefectStore(db_path)
    plan_store = PlanStore(db_path)

    try:
        total_cases = case_store.count()
        enabled_cases = case_store.count(status="启用")
        exec_stats = exec_store.get_statistics(days=30)
        open_defects = defect_store.count_open()
        plan_summary = plan_store.get_summary()

        # ── Refresh & Scheduler Status ────────────────────
        col_refresh, col_sched, col_space = st.columns([1, 2, 3])
        with col_refresh:
            if st.button("🔄 刷新数据", use_container_width=True, key="dash_refresh"):
                st.rerun()
        with col_sched:
            scheduler = st.session_state.get("scheduler")
            if scheduler and scheduler.is_running:
                st.success("🟢 定时调度器运行中")
            else:
                st.caption("⚫ 定时调度器未启动")

        # ── KPI Row ──────────────────────────────────────
        st.markdown("### 平台概览")
        kpi_row([
            ("测试用例", total_cases, f"启用 {enabled_cases}"),
            ("近30天执行", exec_stats["total"], f"通过率 {exec_stats['pass_rate']:.1f}%"),
            ("未关闭缺陷", open_defects, None),
            ("测试计划", plan_summary["total_plans"], f"执行中 {plan_summary['running']}"),
        ])

        # ── Quick Navigation (clickable KPIs) ────────────
        st.caption("快捷导航:")
        nav_cols = st.columns(4)
        nav_items = [
            ("📋 用例管理", "📋 测试用例"),
            ("▶️ 执行测试", "▶️ 测试执行"),
            ("🐛 缺陷追踪", "🐛 缺陷追踪"),
            ("📋 测试计划", "📋 测试计划"),
        ]
        for (label, page), col in zip(nav_items, nav_cols):
            with col:
                if st.button(label, key=f"nav_{page}", use_container_width=True):
                    st.session_state["nav_page"] = page
                    st.rerun()

        # ── Execution Trend (line chart) ─────────────────
        st.divider()
        section_header("执行趋势 (近7天)", "每日执行通过率变化")
        daily = exec_store.get_daily_stats(days=7)
        if daily:
            import pandas as pd
            df = pd.DataFrame(daily)
            if "date" in df.columns and "pass_rate" in df.columns:
                st.line_chart(df.set_index("date")["pass_rate"], use_container_width=True)
            else:
                st.info("暂无足够数据绘制趋势图")
        else:
            st.info("暂无执行记录")

        # ── Defect Severity Pie Chart ────────────────────
        st.divider()
        col_severity, col_recent = st.columns([1, 2])

        with col_severity:
            section_header("缺陷严重度分布")
            all_defects = defect_store.list_all()
            if all_defects:
                sev_counts = {}
                for d in all_defects:
                    sev = d.get("severity", "未知")
                    sev_counts[sev] = sev_counts.get(sev, 0) + 1

                import pandas as pd
                sev_df = pd.DataFrame({
                    "严重度": list(sev_counts.keys()),
                    "数量": list(sev_counts.values()),
                })
                st.bar_chart(sev_df.set_index("严重度"), use_container_width=True)

                # Text summary
                for sev, count in sev_counts.items():
                    icon = {"严重": "🔴", "一般": "🟡", "轻微": "🟢"}.get(sev, "⚪")
                    st.caption(f"{icon} {sev}: {count}")
            else:
                st.info("暂无缺陷")

        with col_recent:
            section_header("近期缺陷", "最近创建的未关闭缺陷")

            defects = defect_store.list_recent(limit=10)
            if defects:
                for d in defects:
                    bug_id = d.get("bug_id", "")
                    title = d.get("bug_title", "")
                    severity = d.get("severity", "")
                    status = d.get("status", "")
                    created = str(d.get("created_at", ""))[:16]
                    cols = st.columns([3, 1, 1, 2])
                    with cols[0]:
                        st.markdown(f"**{bug_id}** {title[:50]}")
                    with cols[1]:
                        st.caption(f"{severity}")
                    with cols[2]:
                        st.caption(status_badge(status))
                    with cols[3]:
                        if st.button("查看", key=f"dash_view_{bug_id}"):
                            st.session_state["selected_defect"] = bug_id
                            st.session_state["nav_page"] = "🐛 缺陷追踪"
                            st.rerun()
            else:
                st.success("暂无未关闭缺陷 🎉")

        # ── Plan Status ──────────────────────────────────
        st.divider()
        section_header("测试计划状态")
        plans = plan_store.list_all(limit=5)
        if plans:
            for p in plans:
                pid = p.get("plan_id", "")
                name = p.get("plan_name", "")
                status = p.get("status", "")
                ptype = p.get("plan_type", "")
                cron = p.get("cron_expression", "")
                cols = st.columns([2, 1, 1, 1, 1])
                with cols[0]:
                    st.markdown(f"**{name}**")
                    if cron:
                        st.caption(f"⏰ `{cron}`")
                with cols[1]:
                    st.caption(f"类型: {ptype}")
                with cols[2]:
                    st.caption(status_badge(status))
                with cols[3]:
                    if st.button("详情", key=f"dash_plan_{pid}"):
                        st.session_state["selected_plan"] = pid
                        st.session_state["nav_page"] = "📋 测试计划"
                        st.rerun()
                with cols[4]:
                    if cron and st.button("⏰", key=f"dash_sched_{pid}", help="查看定时设置"):
                        st.session_state["nav_page"] = "⏰ 定时执行"
                        st.rerun()
        else:
            st.info("暂无测试计划")

    finally:
        case_store.close()
        exec_store.close()
        defect_store.close()
        plan_store.close_connection()
