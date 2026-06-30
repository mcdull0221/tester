"""Knowledge Base page — browse page graph, component strategies, and interaction cache."""

from __future__ import annotations

import streamlit as st

from src.ui.components import kpi_row, section_header


def show():
    st.title("📚 知识库")

    try:
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        kg = KnowledgeGraphStore()
    except Exception as e:
        st.error(f"无法加载知识图谱数据库: {e}")
        return

    try:
        pages = kg.list_all_pages()
        patterns = kg._conn.execute(
            "SELECT * FROM interaction_patterns ORDER BY updated_at DESC"
        ).fetchall()
        patterns = [dict(r) for r in patterns]
        cache = kg._conn.execute(
            "SELECT * FROM interaction_cache ORDER BY hit_count DESC"
        ).fetchall()
        cache = [dict(r) for r in cache]
    finally:
        kg.close()

    kpi_row([
        ("已探索页面", len(pages), None),
        ("组件策略", len(patterns), None),
        ("操作缓存", len(cache), None),
    ])

    st.divider()

    tab_graph, tab_patterns, tab_cache = st.tabs([
        "🗺️ 页面图谱", "🧩 组件策略", "💾 操作缓存",
    ])

    with tab_graph:
        _render_page_graph(pages)

    with tab_patterns:
        _render_patterns(patterns)

    with tab_cache:
        _render_cache(cache)


# ── Page Graph Tab ────────────────────────────────────────────


def _render_page_graph(pages: list[dict]):
    section_header("页面图谱", "所有已探索的页面及其属性")

    if not pages:
        st.info("暂无已探索页面。请先运行探索性测试。")
        return

    search = st.text_input(
        "搜索页面",
        placeholder="输入标题、URL 或页面类型关键词...",
        key="kb_page_search",
    )

    if search:
        kw = search.lower()
        pages = [
            p for p in pages
            if kw in (p.get("title", "") or "").lower()
            or kw in (p.get("url", "") or "").lower()
            or kw in (p.get("page_type", "") or "").lower()
        ]

    section_header(f"页面列表 ({len(pages)})")

    if not pages:
        st.info("无匹配的页面。")
        return

    import pandas as pd
    rows = []
    for p in pages:
        rows.append({
            "标题": (p.get("title", "") or "")[:60],
            "URL": (p.get("url", "") or "")[:80],
            "页面类型": p.get("page_type", "未知"),
            "元素数": p.get("element_count", 0),
            "深度分": round(p.get("depth_score", 0), 2),
            "探索时间": (p.get("explored_at", "") or "")[:16],
        })

    st.dataframe(
        pd.DataFrame(rows),
        width="stretch",
        hide_index=True,
        height=min(400, 40 + len(rows) * 35),
    )

    platforms = {}
    for p in pages:
        url = p.get("url", "")
        if url:
            from urllib.parse import urlparse
            host = urlparse(url).hostname or "未知"
            platforms.setdefault(host, 0)
            platforms[host] += 1

    if platforms:
        st.divider()
        section_header("平台分布")
        for host, count in sorted(platforms.items(), key=lambda x: -x[1]):
            st.markdown(f"  🌐 **{host}** — {count} 个页面")


# ── Component Patterns Tab ────────────────────────────────────


def _render_patterns(patterns: list[dict]):
    section_header("组件交互策略", "自动学习的组件类型与最佳交互策略")

    if not patterns:
        st.info("暂无组件策略数据。执行探索性测试后，系统会自动学习组件交互模式。")
        return

    search = st.text_input(
        "搜索策略",
        placeholder="输入平台或组件类型关键词...",
        key="kb_pattern_search",
    )

    if search:
        kw = search.lower()
        patterns = [
            p for p in patterns
            if kw in (p.get("platform", "") or "").lower()
            or kw in (p.get("component_type", "") or "").lower()
            or kw in (p.get("recommended_strategy", "") or "").lower()
        ]

    section_header(f"策略列表 ({len(patterns)})")

    import pandas as pd
    rows = []
    for p in patterns:
        success_rate = p.get("success_rate", 0)
        rate_str = f"{success_rate * 100:.0f}%" if success_rate else "N/A"
        rows.append({
            "平台": p.get("platform", ""),
            "组件类型": p.get("component_type", ""),
            "推荐策略": p.get("recommended_strategy", ""),
            "成功率": rate_str,
            "样本数": p.get("sample_count", 0),
            "更新时间": (p.get("updated_at", "") or "")[:16],
        })

    st.dataframe(
        pd.DataFrame(rows),
        width="stretch",
        hide_index=True,
        height=min(400, 40 + len(rows) * 35),
    )

    st.divider()
    section_header("策略统计")

    platforms = {}
    for p in patterns:
        plat = p.get("platform", "未知")
        platforms.setdefault(plat, {"count": 0, "total_rate": 0.0})
        platforms[plat]["count"] += 1
        platforms[plat]["total_rate"] += p.get("success_rate", 0)

    cols = st.columns(min(len(platforms), 4))
    for i, (plat, info) in enumerate(sorted(platforms.items(), key=lambda x: -x[1]["count"])):
        with cols[i % len(cols)]:
            avg_rate = info["total_rate"] / info["count"] if info["count"] else 0
            st.metric(
                plat,
                f"{info['count']} 策略",
                delta=f"平均成功率 {avg_rate * 100:.0f}%",
            )


# ── Interaction Cache Tab ─────────────────────────────────────


def _render_cache(cache: list[dict]):
    section_header("操作缓存", "交互操作的定位策略缓存，减少视觉模型调用")

    if not cache:
        st.info("暂无操作缓存数据。执行测试后系统会自动缓存成功的交互定位策略。")
        return

    search = st.text_input(
        "搜索缓存",
        placeholder="输入平台、操作描述或定位策略关键词...",
        key="kb_cache_search",
    )

    if search:
        kw = search.lower()
        cache = [
            c for c in cache
            if kw in (c.get("platform", "") or "").lower()
            or kw in (c.get("action_desc", "") or "").lower()
            or kw in (c.get("locator_hint", "") or "").lower()
            or kw in (c.get("strategy", "") or "").lower()
        ]

    success_only = st.checkbox("仅显示成功记录", key="kb_cache_success_only")
    if success_only:
        cache = [c for c in cache if c.get("success")]

    section_header(f"缓存记录 ({len(cache)})")

    import pandas as pd
    rows = []
    for c in cache:
        rows.append({
            "平台": c.get("platform", ""),
            "页面签名": (c.get("page_signature", "") or "")[:40],
            "操作描述": (c.get("action_desc", "") or "")[:40],
            "定位策略": c.get("strategy", ""),
            "定位提示": (c.get("locator_hint", "") or "")[:50],
            "状态": "✅ 成功" if c.get("success") else "❌ 失败",
            "命中次数": c.get("hit_count", 0),
            "更新时间": (c.get("updated_at", "") or "")[:16],
        })

    st.dataframe(
        pd.DataFrame(rows),
        width="stretch",
        hide_index=True,
        height=min(500, 40 + len(rows) * 35),
    )

    st.divider()
    section_header("缓存统计")

    total = len(cache)
    successes = sum(1 for c in cache if c.get("success"))
    total_hits = sum(c.get("hit_count", 0) for c in cache)

    kpi_row([
        ("总缓存数", total, None),
        ("成功记录", successes, None),
        ("失败记录", total - successes, None),
        ("总命中次数", total_hits, None),
    ])

    strategies = {}
    for c in cache:
        s = c.get("strategy", "未知") or "未知"
        strategies.setdefault(s, {"count": 0, "hits": 0})
        strategies[s]["count"] += 1
        strategies[s]["hits"] += c.get("hit_count", 0)

    if strategies:
        st.divider()
        section_header("策略分布")
        for s, info in sorted(strategies.items(), key=lambda x: -x[1]["hits"]):
            st.markdown(f"  🔧 **{s}** — {info['count']} 条记录, {info['hits']} 次命中")
