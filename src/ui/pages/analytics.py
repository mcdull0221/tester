"""Streamlit analytics page — trend charts and distribution analysis."""

import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

from src.analytics.trend_analyzer import TrendAnalyzer
from src.utils.config import load_config


def _get_db_path() -> str:
    config = load_config()
    return config.get("database", {}).get("path", "data/platform.db")


def render():
    show()

def show():
    st.title("📈 趋势分析")
    st.markdown("执行趋势、缺陷分布、模块故障分析")

    db_path = _get_db_path()
    analyzer = TrendAnalyzer(db_path)

    days = st.sidebar.slider("统计天数", 7, 90, 30, step=7)

    with st.spinner("加载趋势数据..."):
        trend_data = analyzer.summary(days=days)

    # ── KPI Row ──
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("总执行数", trend_data["total_executions"])
    col2.metric("平均通过率", f"{trend_data['avg_pass_rate']}%")
    col3.metric("新增缺陷", trend_data["total_defects"])
    col4.metric("统计天数", days)

    st.divider()

    # ── Daily Pass Rate Chart ──
    st.subheader("📊 每日通过率趋势")
    pass_data = trend_data["pass_rate_trend"]
    if pass_data and any(d["total"] > 0 for d in pass_data):
        import pandas as pd
        df_pass = pd.DataFrame(pass_data)
        df_pass = df_pass[df_pass["total"] > 0]
        if not df_pass.empty:
            chart_data = df_pass.set_index("date")[["passed", "failed", "skipped"]]
            st.bar_chart(chart_data, use_container_width=True)

            # Pass rate line
            st.caption("通过率变化")
            rate_data = df_pass.set_index("date")[["pass_rate"]]
            st.line_chart(rate_data, use_container_width=True)
        else:
            st.info("所选时间范围内无执行数据")
    else:
        st.info("尚无执行数据 — 运行一些测试用例后这里会显示趋势图")

    st.divider()

    # ── Defect Discovery Trend ──
    st.subheader("🐛 每日缺陷发现数")
    defect_data = trend_data["defect_trend"]
    if defect_data and any(d["count"] > 0 for d in defect_data):
        import pandas as pd
        df_def = pd.DataFrame(defect_data)
        df_def = df_def[df_def["count"] > 0]
        if not df_def.empty:
            chart_def = df_def.set_index("date")[["count"]]
            st.bar_chart(chart_def, use_container_width=True)
        else:
            st.info("所选时间范围内无新增缺陷")
    else:
        st.info("尚无缺陷数据")

    st.divider()

    # ── Module Failure Distribution ──
    col_left, col_right = st.columns([3, 2])

    with col_left:
        st.subheader("📦 按模块故障分布")
        module_data = trend_data["module_failures"]
        if module_data:
            import pandas as pd
            df_mod = pd.DataFrame(module_data)
            st.dataframe(
                df_mod,
                column_config={
                    "module": "模块",
                    "failures": "失败数",
                    "total": "总计",
                    "fail_rate": st.column_config.NumberColumn("失败率", format="%.1f%%"),
                },
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("无模块级故障数据")

    with col_right:
        st.subheader("📋 近期计划统计")
        plan_data = trend_data["plan_stats"]
        if plan_data:
            for p in plan_data[:8]:
                emoji = "✅" if p["pass_rate"] >= 80 else "⚠️" if p["pass_rate"] >= 50 else "❌"
                st.markdown(
                    f"{emoji} **{p['plan_name'][:20]}** — {p['pass_rate']}% "
                    f"({p['passed']}/{p['total']})"
                )
        else:
            st.info("无近期计划数据")
