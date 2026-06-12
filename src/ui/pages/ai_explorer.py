"""AI Explorer page — autonomous page exploration and test point discovery.

Connects to real TestAgent for exploration and displays results from database.
"""
from __future__ import annotations
import streamlit as st
import json
import os
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def show():
    """Render the AI Explorer page."""
    st.title("🤖 AI 探索")
    st.caption("自主探索页面功能，发现测试点，生成测试用例")

    # Load existing reports
    reports = _load_reports()

    # Tabs
    tab_explore, tab_history, tab_stats = st.tabs(["🔍 探索新页面", "📋 历史报告", "📊 统计概览"])

    with tab_explore:
        _show_explore_tab()

    with tab_history:
        _show_history_tab(reports)

    with tab_stats:
        _show_stats_tab(reports)


def _show_explore_tab():
    """Show the exploration configuration and execution."""
    st.subheader("探索配置")

    with st.form("explore_form"):
        col1, col2 = st.columns(2)
        with col1:
            url = st.text_input(
                "目标 URL",
                value="https://app.example.com/#/device/list/iot",
                help="输入要探索的页面 URL"
            )
            module_name = st.text_input(
                "模块名称",
                value="设备中心",
                help="例如: 设备中心、订单中心"
            )
        with col2:
            max_depth = st.slider("探索深度", 1, 5, 1)
            assertion_level = st.selectbox(
                "断言级别",
                ["basic", "semantic", "regression"],
                index=0,
                help="basic: DOM检查; semantic: VL语义; regression: 截图对比"
            )

        submitted = st.form_submit_button("🔍 开始探索", type="primary")

    if submitted:
        with st.spinner("探索中... 预计需要 1-2 分钟"):
            result = _run_exploration(
                url=url,
                module_name=module_name,
                max_depth=max_depth,
            )
            st.session_state["exploration_result"] = result

    # Display results
    if "exploration_result" in st.session_state:
        _display_results(st.session_state["exploration_result"])


def _show_history_tab(reports: list):
    """Show exploration history."""
    st.subheader("探索历史")

    if not reports:
        st.info("暂无探索记录")
        return

    # Report selector
    report_options = [
        f"#{r['id']} - {r['module_name']} ({r['created_at'][:10]})"
        for r in reports
    ]
    selected_idx = st.selectbox(
        "选择报告",
        range(len(report_options)),
        format_func=lambda i: report_options[i]
    )

    if selected_idx is not None:
        report = reports[selected_idx]
        _display_report_detail(report)


def _show_stats_tab(reports: list):
    """Show exploration statistics."""
    st.subheader("探索统计")

    if not reports:
        st.info("暂无探索数据")
        return

    # Calculate stats
    total_reports = len(reports)
    total_test_points = 0
    total_cases = 0
    modules = set()

    for r in reports:
        modules.add(r["module_name"])
        try:
            tp = json.loads(r.get("test_points", "[]"))
            sc = json.loads(r.get("suggested_cases", "[]"))
            total_test_points += len(tp)
            total_cases += len(sc)
        except:
            pass

    # Display metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("探索报告", total_reports)
    col2.metric("覆盖模块", len(modules))
    col3.metric("测试点总数", total_test_points)
    col4.metric("建议用例总数", total_cases)

    # Module breakdown
    st.subheader("按模块统计")
    module_stats = {}
    for r in reports:
        mod = r["module_name"]
        if mod not in module_stats:
            module_stats[mod] = {"reports": 0, "test_points": 0, "cases": 0}
        module_stats[mod]["reports"] += 1
        try:
            tp = json.loads(r.get("test_points", "[]"))
            sc = json.loads(r.get("suggested_cases", "[]"))
            module_stats[mod]["test_points"] += len(tp)
            module_stats[mod]["cases"] += len(sc)
        except:
            pass

    for mod, stats in module_stats.items():
        with st.expander(f"{mod} ({stats['reports']} 报告)"):
            col1, col2, col3 = st.columns(3)
            col1.metric("测试点", stats["test_points"])
            col2.metric("建议用例", stats["cases"])
            col3.metric("报告数", stats["reports"])


def _run_exploration(url: str, module_name: str, max_depth: int) -> dict:
    """Run exploration using real TestAgent."""
    try:
        # Import and initialize TestAgent
        from src.storage.exploration_store import ExplorationStore
        from src.storage.assertion_store import AssertionStore
        from src.storage.learning_store import LearningStore
        from src.agents.test_agent import TestAgent
        from src.ai.llm_client import LLMClient
        from unittest.mock import MagicMock

        db_path = str(PROJECT_ROOT / "data" / "platform.db")
        exploration_store = ExplorationStore(db_path=db_path)
        assertion_store = AssertionStore(db_path=db_path)
        learning_store = LearningStore(db_path=db_path)

        agent = TestAgent(
            case_store=MagicMock(),
            pokb=MagicMock(),
            rag_engine=MagicMock(),
            execution_store=MagicMock(),
            exploration_store=exploration_store,
            assertion_store=assertion_store,
            learning_store=learning_store,
        )

        # Run exploration
        result = agent.execute_mode(
            "explore",
            url=url,
            module_name=module_name,
            max_depth=max_depth,
        )

        # Cleanup
        exploration_store.close()
        assertion_store.close()
        learning_store.close()

        return result

    except Exception as e:
        st.error(f"探索失败: {e}")
        return {
            "module_name": module_name,
            "url": url,
            "pages_visited": 0,
            "test_points": [],
            "suggested_cases": [],
            "pokb_updates": [],
            "page_graph": {},
            "error": str(e),
        }


def _display_results(result: dict):
    """Display exploration results."""
    st.divider()
    st.subheader("探索结果")

    if result.get("error"):
        st.error(f"探索出错: {result['error']}")
        return

    # Overview metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("发现页面", result.get("pages_visited", 0))
    col2.metric("测试点", len(result.get("test_points", [])))
    col3.metric("建议用例", len(result.get("suggested_cases", [])))
    col4.metric("POKB更新", len(result.get("pokb_updates", [])))

    # Test points
    if result.get("test_points"):
        with st.expander(f"📋 测试点 ({len(result['test_points'])})", expanded=True):
            for i, tp in enumerate(result["test_points"][:20], 1):
                priority = tp.get("priority_hint", "P2")
                desc = tp.get("description", "")
                dimension = tp.get("dimension", "")
                st.markdown(f"**{i}. [{priority}]** {desc}")
                if dimension:
                    st.caption(f"维度: {dimension}")

    # Suggested cases
    if result.get("suggested_cases"):
        with st.expander(f"📝 建议用例 ({len(result['suggested_cases'])})"):
            for case in result["suggested_cases"][:20]:
                priority = case.get("priority", "P2")
                test_item = case.get("test_item", "")
                st.markdown(f"- **[{priority}]** {test_item}")

    # POKB updates
    if result.get("pokb_updates"):
        with st.expander(f"🔧 POKB 更新建议 ({len(result['pokb_updates'])})"):
            for update in result["pokb_updates"][:10]:
                action = update.get("action", "")
                elem = update.get("element_name", "")
                st.markdown(f"- **{action}**: {elem}")

    # Page graph
    if result.get("page_graph"):
        with st.expander("🗺️ 页面跳转图"):
            for source, targets in result["page_graph"].items():
                for t in targets:
                    st.markdown(f"- {source} → **{t['target']}** ({t['action']})")


def _display_report_detail(report: dict):
    """Display detailed report information."""
    st.markdown(f"### 报告 #{report['id']}")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"**模块**: {report['module_name']}")
        st.markdown(f"**URL**: {report['url']}")
    with col2:
        st.markdown(f"**创建时间**: {report['created_at']}")

    # Parse and display test points
    try:
        test_points = json.loads(report.get("test_points", "[]"))
        if test_points:
            st.subheader(f"测试点 ({len(test_points)})")
            for i, tp in enumerate(test_points[:30], 1):
                priority = tp.get("priority_hint", "P2")
                desc = tp.get("description", "")
                st.markdown(f"**{i}. [{priority}]** {desc}")
    except:
        pass

    # Parse and display suggested cases
    try:
        suggested_cases = json.loads(report.get("suggested_cases", "[]"))
        if suggested_cases:
            st.subheader(f"建议用例 ({len(suggested_cases)})")
            for case in suggested_cases[:20]:
                priority = case.get("priority", "P2")
                test_item = case.get("test_item", "")
                st.markdown(f"- **[{priority}]** {test_item}")
    except:
        pass


def _load_reports() -> list:
    """Load exploration reports from database."""
    try:
        from src.storage.exploration_store import ExplorationStore

        db_path = str(PROJECT_ROOT / "data" / "platform.db")
        store = ExplorationStore(db_path=db_path)
        reports = store.list_recent(limit=50)
        store.close()
        return reports
    except Exception as e:
        st.warning(f"加载报告失败: {e}")
        return []
