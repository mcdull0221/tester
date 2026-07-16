"""Dashboard page — KPI overview for exploratory testing platform."""

import streamlit as st


def show():
    st.title("📊 仪表板")
    st.caption("AI 驱动的多端探索性测试平台")

    # Load stats
    stats = _load_stats()

    # KPI cards
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("已探索页面", stats["pages_explored"])
    with col2:
        st.metric("测试用例", stats["cases_total"])
    with col3:
        st.metric("发现缺陷", stats["gaps_found"])
    with col4:
        st.metric("执行次数", stats["executions"])

    st.divider()

    # Smartness metrics
    try:
        from src.storage.experience_store import ExperienceStore
        from src.core.explorer.metrics_engine import MetricsEngine
        from src.storage.knowledge_graph_store import KnowledgeGraphStore as KGStore

        exp_store = ExperienceStore()
        kg_store = KGStore()
        metrics_engine = MetricsEngine(exp_store, kg_store)
        m = metrics_engine.get_dashboard_metrics(days=30)

        if m["efficiency_trend"]:
            st.subheader("📈 探索效率趋势")
            try:
                import pandas as pd
                df = pd.DataFrame(m["efficiency_trend"])
                if not df.empty:
                    st.line_chart(df.set_index("metric_date")["metric_value"])
            except Exception:
                pass

        # Token 用量
        if m.get("latest_total_tokens", 0) > 0:
            st.subheader("🔢 Token 用量（最近）")
            c1, c2, c3 = st.columns(3)
            c1.metric("VL 调用次数", f"{m.get('latest_vl_calls', 0)}")
            c2.metric("预估 Input Tokens", f"{m.get('latest_total_tokens', 0):,}")
            c3.metric("预估总 Tokens", f"{m.get('latest_total_tokens', 0):,}")

        exp_store.close()
        kg_store.close()
    except Exception:
        pass

    # Platform distribution
    st.subheader("平台分布")
    platform_data = stats.get("platforms", {})
    if platform_data:
        cols = st.columns(len(platform_data))
        for i, (platform, count) in enumerate(platform_data.items()):
            with cols[i]:
                st.metric(platform.capitalize(), count)
    else:
        st.info("暂无平台数据")

    st.divider()

    # Recent explorations
    st.subheader("最近探索")
    recent = stats.get("recent_explorations", [])
    if recent:
        for exp in recent[:5]:
            status = exp.get("status", "unknown")
            status_emoji = {"pending": "⏳", "running": "🔄", "completed": "✅", "failed": "❌"}.get(status, "❓")
            st.write(f"{status_emoji} {exp.get('target', 'Unknown')} ({exp.get('platform', 'web')}) - {status}")
    else:
        st.info("暂无探索记录")

    # Quick actions
    st.divider()
    st.subheader("快捷操作")
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("🚀 新建探索", width="stretch"):
            st.session_state["nav_page"] = "🚀 新建探索"
            st.rerun()
    with col2:
        if st.button("📋 查看用例", width="stretch"):
            st.session_state["nav_page"] = "📋 测试用例"
            st.rerun()
    with col3:
        if st.button("🗺️ 探索地图", width="stretch"):
            st.session_state["nav_page"] = "🗺️ 探索地图"
            st.rerun()


def _load_stats() -> dict:
    """Load statistics from database."""
    try:
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        store = KnowledgeGraphStore()

        # Count pages
        pages = store.list_all_pages()

        # Count cases
        try:
            rows = store._conn.execute("SELECT COUNT(*) FROM test_cases").fetchone()
            cases_count = rows[0] if rows else 0
        except:
            cases_count = 0

        # Count gaps
        try:
            rows = store._conn.execute("SELECT COUNT(*) FROM bugs").fetchone()
            gaps_count = rows[0] if rows else 0
        except:
            gaps_count = 0

        # Count explorations
        explorations = store.list_explorations()

        # Platform distribution
        platforms = {}
        for page in pages:
            p = page.get("platform", "web")
            platforms[p] = platforms.get(p, 0) + 1

        store.close()

        return {
            "pages_explored": len(pages),
            "cases_total": cases_count,
            "gaps_found": gaps_count,
            "executions": len(explorations),
            "platforms": platforms,
            "recent_explorations": explorations[:5],
        }
    except Exception as e:
        st.error(f"加载统计数据失败: {e}")
        return {
            "pages_explored": 0,
            "cases_total": 0,
            "gaps_found": 0,
            "executions": 0,
            "platforms": {},
            "recent_explorations": [],
        }
