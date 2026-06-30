"""History page — view exploration execution history."""

import streamlit as st


def show():
    st.title("📜 执行历史")

    # Load history
    history = _load_history()

    if history:
        st.write(f"共 {len(history)} 条记录")

        # Filters
        col1, col2 = st.columns(2)
        with col1:
            status_filter = st.selectbox(
                "状态",
                ["全部", "pending", "running", "completed", "failed"],
                key="hist_status",
            )
        with col2:
            search_text = st.text_input("搜索", placeholder="目标 URL...", key="hist_search")

        # Apply filters
        filtered = history
        if status_filter != "全部":
            filtered = [h for h in filtered if h.get("status") == status_filter]
        if search_text:
            q = search_text.lower()
            filtered = [h for h in filtered if q in (h.get("target", "") or "").lower()]

        # Display history
        for exp in filtered:
            status = exp.get("status", "unknown")
            status_emoji = {
                "pending": "⏳",
                "running": "🔄",
                "completed": "✅",
                "failed": "❌",
            }.get(status, "❓")

            with st.expander(f"{status_emoji} {exp.get('target', 'Unknown')} ({exp.get('platform', 'web')})"):
                col1, col2, col3 = st.columns(3)
                with col1:
                    st.write(f"**状态**: {status}")
                with col2:
                    st.write(f"**步数**: {exp.get('step_count', 0)}")
                with col3:
                    st.write(f"**策略**: {exp.get('strategy', 'broad')}")

                st.write(f"**创建时间**: {exp.get('created_at', 'N/A')}")

                if exp.get("error_message"):
                    st.error(f"错误: {exp['error_message']}")
    else:
        st.info("暂无执行记录")
        st.write("运行探索任务后，执行记录会显示在这里。")


def _load_history() -> list[dict]:
    """Load exploration history from database."""
    try:
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        store = KnowledgeGraphStore()

        explorations = store.list_explorations()
        store.close()

        return explorations
    except Exception as e:
        st.error(f"加载历史失败: {e}")
        return []
