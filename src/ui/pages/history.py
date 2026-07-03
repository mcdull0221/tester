"""History page — view exploration execution history with full details."""

import streamlit as st
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def show():
    st.title("📜 执行历史")

    history = _load_history()

    if not history:
        st.info("暂无执行记录")
        st.write("运行探索任务后，执行记录会显示在这里。")
        return

    # Filters
    col1, col2, col3 = st.columns([2, 2, 3])
    with col1:
        status_filter = st.selectbox(
            "状态",
            ["全部", "finished", "running", "failed", "pending"],
            key="hist_status",
        )
    with col2:
        platform_filter = st.selectbox(
            "平台",
            ["全部", "web", "android", "miniprogram", "harmony"],
            key="hist_platform",
        )
    with col3:
        search_text = st.text_input("搜索", placeholder="目标 URL...", key="hist_search")

    # Apply filters
    filtered = history
    if status_filter != "全部":
        filtered = [h for h in filtered if h.get("status") == status_filter]
    if platform_filter != "全部":
        filtered = [h for h in filtered if h.get("platform") == platform_filter]
    if search_text:
        q = search_text.lower()
        filtered = [h for h in filtered if q in (h.get("target", "") or "").lower()]

    st.write(f"共 **{len(filtered)}** 条记录（共 {len(history)} 条）")

    # Display each record
    for exp in filtered:
        status = exp.get("status", "unknown")
        status_emoji = {
            "pending": "⏳", "running": "🔄", "finished": "✅",
            "completed": "✅", "failed": "❌",
        }.get(status, "❓")

        target = exp.get("target", "Unknown")
        platform = exp.get("platform", "web")
        strategy = exp.get("strategy", "broad")
        step_count = exp.get("step_count", 0)
        pages = exp.get("pages_discovered", 0)
        deep_pages = exp.get("pages_deep_explored", 0)
        cases = exp.get("cases_generated", 0)
        coverage = exp.get("coverage_pct", 0)
        created = (exp.get("created_at", "") or "")[:16]
        updated = (exp.get("updated_at", "") or "")[:16]

        # Compute duration
        duration_str = ""
        if created and updated and status in ("finished", "completed", "failed"):
            try:
                t1 = time.mktime(time.strptime(created, "%Y-%m-%d %H:%M"))
                t2 = time.mktime(time.strptime(updated, "%Y-%m-%d %H:%M"))
                dur = t2 - t1
                if dur > 60:
                    duration_str = f"{int(dur//60)}m{int(dur%60)}s"
                else:
                    duration_str = f"{int(dur)}s"
            except Exception:
                pass

        # Header with status emoji and key metrics
        header = f"{status_emoji} {target[:50]}"
        metrics = f" | {strategy} | {step_count}步 | {pages}页 | {cases}用例"
        if coverage > 0:
            metrics += f" | {coverage:.0f}%"
        if duration_str:
            metrics += f" | {duration_str}"

        with st.expander(header + metrics):
            # Overview row
            c1, c2, c3, c4, c5 = st.columns(5)
            c1.metric("状态", status)
            c2.metric("步数", step_count)
            c3.metric("页面", f"{pages}/{deep_pages}")
            c4.metric("用例", cases)
            c5.metric("覆盖率", f"{coverage:.0f}%")

            # Details
            st.markdown(f"**平台**: {platform} | **策略**: {strategy}")
            st.markdown(f"**创建时间**: {created}")
            if duration_str:
                st.markdown(f"**耗时**: {duration_str}")

            # Full URL
            st.markdown(f"**目标 URL**: `{target}`")

            # Path ID for linking to report
            path_id = exp.get("path_id", "")
            if path_id:
                st.markdown(f"**路径 ID**: `{path_id}`")

            # Link to Midscene report
            _render_midscene_link(path_id)

            # Error message
            if exp.get("error_message"):
                st.error(f"错误: {exp['error_message'][:200]}")


def _load_history() -> list[dict]:
    """Load exploration history from exploration_paths table (primary source)."""
    try:
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        store = KnowledgeGraphStore()

        # Primary: exploration_paths has complete data
        rows = store._conn.execute(
            "SELECT * FROM exploration_paths ORDER BY created_at DESC"
        ).fetchall()
        history = [dict(r) for r in rows]

        store.close()
        return history
    except Exception as e:
        st.error(f"加载历史失败: {e}")
        return []
    except Exception as e:
        st.error(f"加载历史失败: {e}")
        return []


def _render_midscene_link(path_id: str):
    """Render a link to the latest Midscene report if available."""
    if not path_id:
        return
    report_dir = PROJECT_ROOT / "midscene_run" / "report"
    if not report_dir.exists():
        return

    # Find the most recent Midscene report
    html_files = sorted(report_dir.glob("midscene_*.html"), key=lambda f: f.stat().st_mtime, reverse=True)
    if html_files:
        latest = html_files[0]
        size_mb = latest.stat().st_size / 1024 / 1024
        st.markdown(f"**最新 Midscene 报告**: `{latest.name}` ({size_mb:.1f} MB)")
