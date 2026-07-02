"""Test Report page — display exploration results with screenshots and bug list."""
from __future__ import annotations

import streamlit as st
import json
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent


def show():
    st.title("📊 测试报告")
    st.caption("探索性测试结果报告")

    # Always show Midscene reports section (independent of exploration records)
    _render_midscene_reports()

    st.divider()

    # Load all completed explorations
    explorations = _load_explorations()

    if not explorations:
        st.info("暂无探索记录报告。请先运行探索测试。")
        st.write("你可以：")
        st.write("1. 前往「新建探索」页面运行测试")
        st.write("2. 选择「🚀 全自动探索」模式")
        st.write("3. 测试完成后报告会自动保存到这里")
        return

    # ── Select exploration ──
    st.markdown("### 探索记录报告")

    # Build options for selectbox
    options = []
    for exp in explorations:
        exp_id = exp.get("id", "Unknown")
        target = exp.get("target", "Unknown")
        status = exp.get("status", "unknown")
        created = (exp.get("created_at", "") or "")[:16]
        options.append(f"#{exp_id} | {target} | {status} | {created}")

    selected_idx = st.selectbox(
        "选择要查看的探索记录",
        options=options,
        key="report_select",
    )

    if not selected_idx:
        return

    # Get selected exploration
    idx = options.index(selected_idx)
    selected_exp = explorations[idx]
    exp_id = selected_exp.get("id")

    # Load full report data
    report = _load_report(exp_id)

    if report:
        _render_report(report)
    else:
        st.error("加载报告数据失败")


def _load_explorations() -> list[dict]:
    """Load all completed explorations from database."""
    try:
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        store = KnowledgeGraphStore()

        explorations = store.list_explorations()

        # Filter to completed/failed only (not running/pending)
        filtered = [e for e in explorations if e.get("status") in ("completed", "failed")]

        store.close()
        return filtered
    except Exception as e:
        st.error(f"加载探索记录失败: {e}")
        return []


def _load_report(exp_id: int) -> dict | None:
    """Load full report data for a specific exploration."""
    try:
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        store = KnowledgeGraphStore()

        # Get exploration record
        exp = store.get_exploration(exp_id)
        if not exp:
            store.close()
            return None

        # Get related data
        pages = store.list_all_pages()
        try:
            rows = store._conn.execute("SELECT * FROM test_cases ORDER BY created_at DESC LIMIT 50").fetchall()
            cases = [dict(r) for r in rows]
        except:
            cases = []

        try:
            rows = store._conn.execute("SELECT * FROM bugs ORDER BY discovered_at DESC LIMIT 50").fetchall()
            bugs = [dict(r) for r in rows]
        except:
            bugs = []

        store.close()

        return {
            "exploration": exp,
            "pages": pages,
            "cases": cases,
            "bugs": bugs,
        }
    except Exception as e:
        st.error(f"加载报告失败: {e}")
        return None


def _render_report(report: dict):
    """Render the exploration report."""
    exp = report["exploration"]
    pages = report["pages"]
    cases = report["cases"]
    bugs = report["bugs"]

    # ── Header ──
    st.markdown(f"### 探索目标: {exp.get('target', 'Unknown')}")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("平台", exp.get("platform", "web"))
    col2.metric("策略", exp.get("strategy", "broad"))
    col3.metric("执行步数", exp.get("step_count", 0))
    col4.metric("状态", exp.get("status", "unknown"))

    st.divider()

    # ── Tabs ──
    tab_summary, tab_bugs, tab_cases, tab_pages, tab_steps, tab_midscene = st.tabs([
        "📊 总览", "🐛 缺陷清单", "📋 测试用例", "🗺️ 页面列表", "📝 执行步骤", "📈 Midscene 报告"
    ])

    with tab_summary:
        _render_summary(report)

    with tab_bugs:
        _render_bugs(bugs)

    with tab_cases:
        _render_cases(cases)

    with tab_pages:
        _render_pages(pages)

    with tab_steps:
        _render_steps(exp)

    with tab_midscene:
        _render_midscene_reports()


def _render_summary(report: dict):
    """Render summary tab."""
    exp = report["exploration"]
    pages = report["pages"]
    cases = report["cases"]
    bugs = report["bugs"]

    st.subheader("探索概览")

    col1, col2 = st.columns(2)
    with col1:
        st.metric("已探索页面", len(pages))
        st.metric("生成用例", len(cases))
    with col2:
        st.metric("发现缺陷", len(bugs))
        st.metric("执行步数", exp.get("step_count", 0))

    # Status
    status = exp.get("status", "unknown")
    if status == "completed":
        st.success("✅ 探索已完成")
    elif status == "failed":
        st.error("❌ 探索失败")
    elif status == "running":
        st.warning("🔄 探索进行中")
    else:
        st.info(f"状态: {status}")

    # Time info
    if exp.get("created_at"):
        st.caption(f"创建时间: {exp['created_at']}")
    if exp.get("finished_at"):
        st.caption(f"完成时间: {exp['finished_at']}")


def _render_bugs(bugs: list[dict]):
    """Render bugs tab."""
    st.subheader(f"缺陷清单 ({len(bugs)} 个)")

    if not bugs:
        st.info("暂无发现缺陷")
        return

    for i, bug in enumerate(bugs):
        severity = bug.get("severity", "unknown")
        severity_color = {"critical": "🔴", "major": "🟠", "minor": "🟡", "info": "🔵"}.get(severity, "⚪")

        with st.expander(f"{severity_color} {bug.get('title', f'缺陷 #{i+1}')}"):
            st.write(f"**严重程度**: {severity}")
            st.write(f"**页面**: {bug.get('page_url', 'N/A')}")
            st.write(f"**描述**: {bug.get('description', 'N/A')}")
            st.write(f"**发现时间**: {bug.get('discovered_at', 'N/A')}")

            # Screenshot if available
            if bug.get("screenshot_path"):
                st.image(bug["screenshot_path"], caption="缺陷截图", width=400)


def _render_cases(cases: list[dict]):
    """Render cases tab."""
    st.subheader(f"测试用例 ({len(cases)} 个)")

    if not cases:
        st.info("暂无生成用例")
        return

    for i, case in enumerate(cases):
        priority = case.get("priority", "P2")
        source = case.get("source", "exploration")

        with st.expander(f"📋 {case.get('name', f'用例 #{i+1}')} [{priority}]"):
            st.write(f"**优先级**: {priority}")
            st.write(f"**来源**: {source}")
            st.write(f"**页面**: {case.get('page_url', 'N/A')}")

            if case.get("steps_json"):
                try:
                    steps = json.loads(case["steps_json"])
                    st.write(f"**步骤数**: {len(steps)}")
                    for j, step in enumerate(steps[:5]):
                        st.write(f"  {j+1}. {step.get('action', '')} {step.get('target', '')}")
                except:
                    pass


def _render_pages(pages: list[dict]):
    """Render pages tab."""
    st.subheader(f"已探索页面 ({len(pages)} 个)")

    if not pages:
        st.info("暂无探索页面")
        return

    # Group by platform
    platforms = {}
    for page in pages:
        p = page.get("platform", "web")
        platforms.setdefault(p, []).append(page)

    for platform, platform_pages in platforms.items():
        st.markdown(f"**{platform.upper()}** ({len(platform_pages)} 个)")
        for page in platform_pages[:10]:
            st.write(f"  - {page.get('title', 'Unknown')} ({page.get('url', 'N/A')})")


def _render_steps(exp: dict):
    """Render execution steps tab."""
    st.subheader("执行步骤详情")

    # Try to load steps from screenshots directory
    screenshots_dir = Path(PROJECT_ROOT) / "data" / "screenshots"

    if not screenshots_dir.exists():
        st.info("暂无执行步骤截图。请先运行探索测试。")
        st.write(f"**总步数**: {exp.get('step_count', 0)}")
        st.write(f"**探索策略**: {exp.get('strategy', 'broad')}")
        st.write(f"**目标**: {exp.get('target', 'N/A')}")
        return

    # List screenshot files
    screenshots = sorted(screenshots_dir.glob("step_*.png"))

    if not screenshots:
        st.info("暂无执行步骤截图")
        return

    st.write(f"共 {len(screenshots)} 个步骤截图")

    # Display steps in a grid
    for i in range(0, len(screenshots), 3):
        cols = st.columns(3)
        for j, col in enumerate(cols):
            idx = i + j
            if idx < len(screenshots):
                screenshot = screenshots[idx]
                step_num = int(screenshot.stem.split("_")[1])
                with col:
                    st.image(str(screenshot), caption=f"步骤 {step_num}", use_container_width=True)


def _render_midscene_reports():
    """Render Midscene HTML reports tab."""
    st.subheader("📈 Midscene 测试报告")

    report_dir = Path(PROJECT_ROOT) / "midscene_run" / "report"
    if not report_dir.exists():
        st.info("暂无 Midscene 报告。Midscene 在每次探索时自动生成 HTML 报告。")
        return

    html_files = sorted(report_dir.glob("midscene_*.html"), key=lambda f: f.stat().st_mtime, reverse=True)

    if not html_files:
        st.info("暂无 Midscene 报告文件。")
        return

    st.write(f"共 **{len(html_files)}** 份 Midscene 报告（按时间倒序）")

    # Show latest report prominently
    latest = html_files[0]
    latest_size = latest.stat().st_size
    latest_time = time.strftime("%Y-%m-%d %H:%M", time.localtime(latest.stat().st_mtime))

    st.markdown(f"### 最新报告")
    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        st.write(f"**{latest.name}**")
        st.caption(f"大小: {latest_size / 1024 / 1024:.1f} MB | 时间: {latest_time}")
    with col2:
        st.download_button(
            label="📥 下载",
            data=latest.read_bytes(),
            file_name=latest.name,
            mime="text/html",
            key="download_latest_report",
        )
    with col3:
        # Try to show report in iframe
        if st.button("👁️ 预览", key="preview_latest_report"):
            st.components.v1.html(
                latest.read_text(encoding="utf-8", errors="replace"),
                height=800,
                scrolling=True,
            )

    st.divider()

    # Show older reports in expandable list
    if len(html_files) > 1:
        st.markdown(f"### 历史报告 ({len(html_files) - 1} 份)")
        for f in html_files[1:20]:  # Show up to 20
            size_mb = f.stat().st_size / 1024 / 1024
            file_time = time.strftime("%Y-%m-%d %H:%M", time.localtime(f.stat().st_mtime))
            with st.expander(f"📄 {f.name} ({size_mb:.1f} MB, {file_time})"):
                col1, col2 = st.columns([3, 1])
                with col1:
                    st.write(f"**文件**: `{f}`")
                    st.write(f"**大小**: {size_mb:.1f} MB")
                    st.write(f"**时间**: {file_time}")
                with col2:
                    st.download_button(
                        label="📥 下载",
                        data=f.read_bytes(),
                        file_name=f.name,
                        mime="text/html",
                        key=f"download_{f.stem}",
                    )
