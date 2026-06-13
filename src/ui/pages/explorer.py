"""Explorer page — autonomous exploratory testing."""
from __future__ import annotations
import streamlit as st
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def show():
    """Render the Explorer page."""
    st.title("🔬 探索性测试")
    st.caption("给定 URL，AI 自动探索页面、理解交互、生成测试")

    tab_explore, tab_monitor, tab_history = st.tabs([
        "🔍 自主探索", "📊 持续监控", "📋 探索历史"
    ])

    with tab_explore:
        _show_explore_tab()

    with tab_monitor:
        _show_monitor_tab()

    with tab_history:
        _show_history_tab()


def _show_explore_tab():
    """Show exploration configuration."""
    st.subheader("探索配置")

    with st.form("explore_form"):
        url = st.text_input(
            "目标 URL",
            value="https://app.example.com/#/",
            help="输入要探索的平台 URL"
        )
        module_name = st.text_input(
            "模块名称",
            value="",
            help="可选：指定模块名"
        )
        max_depth = st.slider("最大探索深度", 1, 5, 2)
        auto_test = st.checkbox("自动执行测试", value=True)

        submitted = st.form_submit_button("🔬 开始探索", type="primary")

    if submitted:
        with st.spinner("AI 正在探索..."):
            result = _run_exploration(url, module_name, max_depth)
            st.session_state["exploration_result"] = result

    if "exploration_result" in st.session_state:
        _display_exploration_result(st.session_state["exploration_result"])


def _show_monitor_tab():
    """Show monitoring configuration."""
    st.subheader("持续监控")
    st.info("配置定时巡检或变更触发，自动重新探索并对比变化")


def _show_history_tab():
    """Show exploration history."""
    st.subheader("探索历史")
    st.info("显示历史探索记录和变化趋势")


def _run_exploration(url, module_name, max_depth):
    """Run exploration using ExplorerAgent."""
    try:
        from src.explorers.explorer_agent import ExplorerAgent
        agent = ExplorerAgent()
        return agent.explore_url(url, module_name, max_depth)
    except Exception as e:
        st.error(f"探索失败: {e}")
        return {"error": str(e)}


def _display_exploration_result(result):
    """Display exploration results."""
    st.divider()
    st.subheader("探索结果")

    if result.get("error"):
        st.error(f"探索出错: {result['error']}")
        return

    col1, col2, col3 = st.columns(3)
    col1.metric("访问页面", result.get("pages_visited", 0))
    col2.metric("发现交互", len(result.get("interactions", [])))
    col3.metric("生成场景", len(result.get("scenarios", [])))

    if result.get("analysis"):
        with st.expander("📊 页面分析", expanded=True):
            st.json(result["analysis"])

    if result.get("interactions"):
        with st.expander(f"🔗 发现的交互 ({len(result['interactions'])})"):
            for inter in result["interactions"]:
                st.markdown(f"- **{inter['name']}** ({inter['action_type']})")

    if result.get("dependencies"):
        with st.expander(f"🔗 交互依赖 ({len(result['dependencies'])})"):
            for dep in result["dependencies"]:
                st.markdown(f"- {dep['source']} → {dep['target']} ({dep['dependency_type']})")

    if result.get("scenarios"):
        with st.expander(f"📝 生成的测试场景 ({len(result['scenarios'])})"):
            for sc in result["scenarios"]:
                st.markdown(f"- **{sc.get('name', '')}**")
