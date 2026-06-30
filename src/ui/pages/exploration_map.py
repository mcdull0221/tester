"""Exploration Map page — interactive tree visualization with plotly."""

from __future__ import annotations

import streamlit as st
import json


def show():
    st.title("🗺️ 探索地图")

    # Load data
    kg = None
    try:
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        kg = KnowledgeGraphStore()
    except Exception as e:
        st.error(f"无法加载数据库: {e}")
        return

    try:
        # Page tree nodes (v2 with composite key)
        try:
            tree_nodes = kg.list_all_page_nodes_v2()
        except Exception:
            tree_nodes = []

        # Navigation edges
        try:
            edges = kg.get_navigation_tree()
        except Exception:
            rows = kg._conn.execute("SELECT * FROM navigation_edges ORDER BY id").fetchall()
            edges = [dict(r) for r in rows]

        # Exploration paths
        try:
            paths = kg.list_paths()
        except Exception:
            paths = []

        # Coverage
        try:
            coverage = kg.compute_coverage("")
        except Exception:
            coverage = 0.0

        # Test cases
        try:
            all_cases = kg._conn.execute("SELECT * FROM test_cases ORDER BY id DESC").fetchall()
            cases = [dict(r) for r in all_cases]
        except Exception:
            cases = []

        # Exploration steps (detailed step-by-step records)
        all_steps = []
        for p in paths:
            try:
                steps = kg.get_path_steps(p["path_id"])
                all_steps.extend(steps)
            except Exception:
                pass
    finally:
        kg.close()

    # KPIs
    from src.ui.components import kpi_row
    total_nodes = len(tree_nodes)
    visited = sum(1 for n in tree_nodes if n.get("visited"))
    kpi_row([
        ("已发现页面", total_nodes, None),
        ("已深度探索", visited, None),
        ("导航关系", len(edges), None),
        ("探索路径", len(paths), None),
        ("生成用例", len(cases), None),
    ])

    st.divider()

    # Tabs
    tab_tree, tab_list, tab_cases, tab_paths, tab_rules, tab_defects = st.tabs([
        "🌳 探索树", "📋 页面列表", "📝 测试用例", "🛤️ 探索路径",
        "📏 规则库", "🐛 缺陷模式",
    ])

    with tab_tree:
        _render_explorer_tree(tree_nodes, edges)

    with tab_list:
        _render_page_list(tree_nodes, edges)

    with tab_cases:
        _render_test_cases(cases)

    with tab_paths:
        _render_paths(paths, all_steps)

    with tab_rules:
        _render_rules()

    with tab_defects:
        _render_defect_patterns()


# ══════════════════════════════════════════════════════════════
# Interactive Tree (plotly)
# ══════════════════════════════════════════════════════════════

def _render_explorer_tree(tree_nodes: list[dict], edges: list[dict]):
    if not tree_nodes:
        st.info("暂无探索数据。请先运行探索性测试。")
        return

    st.subheader("交互式探索树")
    st.caption("节点颜色: 灰=未探索, 蓝=已访问, 绿=有测试用例 | 悬停查看详情")

    import plotly.graph_objects as go
    import math

    # Build adjacency
    url_map = {}
    for n in tree_nodes:
        url = n.get("url", "")
        pt = n.get("page_type", "unknown")
        key = f"{url}|{pt}"
        url_map[key] = n

    # Layout: tree layout from edges
    node_positions = {}
    children_of = {}
    all_source_keys = set()
    all_target_keys = set()

    for e in edges:
        src = e.get("source_url", "")
        tgt = e.get("target_url", "")
        src_trigger = e.get("trigger_description", "")

        # Find matching page_types
        src_key = _find_node_key(url_map, src)
        tgt_key = _find_node_key(url_map, tgt)

        if src_key and tgt_key:
            children_of.setdefault(src_key, []).append((tgt_key, src_trigger))
            all_source_keys.add(src_key)
            all_target_keys.add(tgt_key)

    # Find root nodes (no incoming edges)
    root_keys = [k for k in url_map if k not in all_target_keys]
    if not root_keys:
        root_keys = list(url_map.keys())[:1]

    # Assign positions using BFS
    level_width = {}
    level_count = {}
    queue = [(k, 0) for k in root_keys]
    visited_set = set()

    while queue:
        key, level = queue.pop(0)
        if key in visited_set:
            continue
        visited_set.add(key)

        level_count.setdefault(level, 0)
        x = level_count[level]
        node_positions[key] = (x * 2.5, -level * 2.0)
        level_count[level] += 1

        for child_key, _ in children_of.get(key, []):
            if child_key not in visited_set:
                queue.append((child_key, level + 1))

    # Add unvisited nodes
    for key in url_map:
        if key not in node_positions:
            max_level = max(level_count.keys()) if level_count else 0
            x = level_count.get(max_level + 1, 0)
            node_positions[key] = (x * 2.5, -(max_level + 1) * 2.0)
            level_count.setdefault(max_level + 1, 0)
            level_count[max_level + 1] += 1

    # Build traces
    edge_x, edge_y = [], []
    for src_key, children in children_of.items():
        if src_key not in node_positions:
            continue
        x0, y0 = node_positions[src_key]
        for tgt_key, _ in children:
            if tgt_key in node_positions:
                x1, y1 = node_positions[tgt_key]
                edge_x.extend([x0, x1, None])
                edge_y.extend([y0, y1, None])

    edge_trace = go.Scatter(
        x=edge_x, y=edge_y, mode="lines",
        line=dict(width=1.5, color="#888"),
        hoverinfo="none", showlegend=False,
    )

    # Node data
    node_x, node_y, node_text, node_color, node_size, node_hover = [], [], [], [], [], []
    for key, (x, y) in node_positions.items():
        n = url_map.get(key, {})
        url = n.get("url", "")
        pt = n.get("page_type", "unknown")
        visited = n.get("visited", 0)

        # Short label
        parts = url.split("/")
        label = parts[-1] if parts else url
        if len(label) > 25:
            label = label[:22] + "..."
        if not label:
            label = pt

        node_x.append(x)
        node_y.append(y)
        node_text.append(label)
        node_size.append(18 if visited else 12)

        if visited:
            node_color.append("#4CAF50")
        else:
            node_color.append("#BDBDBD")

        hover = f"<b>{url}</b><br>类型: {pt}<br>状态: {'已探索' if visited else '未探索'}"
        node_hover.append(hover)

    node_trace = go.Scatter(
        x=node_x, y=node_y, mode="markers+text",
        text=node_text, textposition="top center",
        textfont=dict(size=10),
        marker=dict(size=node_size, color=node_color,
                    line=dict(width=1.5, color="#333")),
        hovertext=node_hover, hoverinfo="text",
        showlegend=False,
    )

    fig = go.Figure(data=[edge_trace, node_trace])
    fig.update_layout(
        showlegend=False,
        hovermode="closest",
        margin=dict(l=20, r=20, t=30, b=20),
        xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
        height=max(400, len(node_x) * 35),
        plot_bgcolor="#fafafa",
    )

    st.plotly_chart(fig, use_container_width=True)

    # Legend
    st.markdown(
        '<span style="color:#BDBDBD">●</span> 未探索 &nbsp;&nbsp; '
        '<span style="color:#4CAF50">●</span> 已探索',
        unsafe_allow_html=True,
    )


def _find_node_key(url_map: dict, url: str) -> str | None:
    """Find node_key matching a URL in the url_map."""
    for key in url_map:
        if key.startswith(url + "|"):
            return key
    # Fallback: match by URL alone
    for key in url_map:
        if url_map[key].get("url") == url:
            return key
    return None


# ══════════════════════════════════════════════════════════════
# Page List
# ══════════════════════════════════════════════════════════════

def _render_page_list(tree_nodes: list[dict], edges: list[dict]):
    if not tree_nodes:
        st.info("暂无已探索页面。")
        return

    search = st.text_input("搜索页面", placeholder="输入 URL 或类型关键词...", key="em_search_v2")
    if search:
        kw = search.lower()
        tree_nodes = [n for n in tree_nodes if kw in (n.get("url", "") or "").lower()
                      or kw in (n.get("page_type", "") or "").lower()
                      or kw in (n.get("title", "") or "").lower()]

    outgoing = {}
    for e in edges:
        src = e.get("source_url", "")
        outgoing.setdefault(src, []).append(e)

    st.markdown(f"**页面列表** ({len(tree_nodes)})")

    for n in tree_nodes:
        url = n.get("url", "")
        pt = n.get("page_type", "unknown")
        title = n.get("title", "") or url
        visited = n.get("visited", 0)
        depth = n.get("depth", 0)
        status_icon = "🟢" if visited else "⚪"

        out_edges = outgoing.get(url, [])

        with st.expander(f"{status_icon} {title}  ·  {pt}  ·  {len(out_edges)} 条出链"):
            c1, c2, c3 = st.columns(3)
            c1.metric("页面类型", pt)
            c2.metric("深度", depth)
            c3.metric("状态", "已探索" if visited else "未探索")

            st.caption(f"URL: `{url}`")

            # Show elements if available
            elements_json = n.get("elements_json", "")
            if elements_json:
                try:
                    elements = json.loads(elements_json) if isinstance(elements_json, str) else elements_json
                    if elements:
                        st.markdown("**可交互元素:**")
                        for el in elements[:10]:
                            st.markdown(f"  - [{el.get('id', '?')}] {el.get('type', '?')}: {el.get('text', '?')}")
                except (json.JSONDecodeError, TypeError):
                    pass

            if out_edges:
                st.markdown("**导航出链:**")
                for e in out_edges:
                    trigger = e.get("trigger_description", "")
                    st.markdown(f"  → `{e.get('target_url', '')}` {trigger}")


# ══════════════════════════════════════════════════════════════
# Test Cases
# ══════════════════════════════════════════════════════════════

def _render_test_cases(cases: list[dict]):
    if not cases:
        st.info("暂无测试用例。探索过程中会自动生成。")
        return

    # Stats
    total = len(cases)
    st.markdown(f"**测试用例** ({total})")

    # Filter
    col1, col2 = st.columns(2)
    with col1:
        priority_filter = st.selectbox("优先级", ["全部", "P0", "P1", "P2"], key="case_priority")
    with col2:
        source_filter = st.selectbox("来源", ["全部", "exploration", "requirement"], key="case_source")

    filtered = cases
    if priority_filter != "全部":
        filtered = [c for c in filtered if c.get("priority") == priority_filter]
    if source_filter != "全部":
        filtered = [c for c in filtered if c.get("source") == source_filter]

    st.caption(f"筛选后: {len(filtered)} 条")

    for c in filtered:
        name = c.get("name", "未命名")
        priority = c.get("priority", "P2")
        page_url = c.get("page_url", "")
        source = c.get("source", "")
        steps_json = c.get("steps_json", "[]")

        color_map = {"P0": "red", "P1": "orange", "P2": "blue"}
        priority_color = color_map.get(priority, "gray")

        with st.expander(f"[{priority}] {name}  ·  {source}"):
            st.caption(f"页面: `{page_url}`")
            try:
                steps = json.loads(steps_json) if isinstance(steps_json, str) else steps_json
                if steps:
                    st.markdown("**操作步骤:**")
                    for i, step in enumerate(steps, 1):
                        action = step.get("action", "")
                        target = step.get("target", "")
                        desc = step.get("description", "")
                        value = step.get("value", "")
                        line = f"{i}. **{action}** → {target}"
                        if value:
                            line += f' = "{value}"'
                        if desc:
                            line += f"  _{desc}_"
                        st.markdown(line)
            except (json.JSONDecodeError, TypeError):
                st.code(steps_json)


# ══════════════════════════════════════════════════════════════
# Exploration Paths
# ══════════════════════════════════════════════════════════════

def _render_paths(paths: list[dict], all_steps: list[dict] = None):
    if not paths:
        st.info("暂无探索路径。")
        return

    st.markdown(f"**探索路径** ({len(paths)})")

    # Index steps by path_id
    steps_by_path = {}
    for s in (all_steps or []):
        pid = s.get("path_id", "")
        steps_by_path.setdefault(pid, []).append(s)

    for p in paths:
        path_id = p.get("path_id", "")
        status = p.get("status", "")
        step_count = p.get("step_count", 0)
        pages_discovered = p.get("pages_discovered", 0)
        cases_generated = p.get("cases_generated", 0)
        coverage = p.get("coverage_pct", 0)
        created = (p.get("created_at", "") or "")[:16]

        status_icon = "✅" if status == "completed" else "🔄" if status == "running" else "⏹️"

        with st.expander(f"{status_icon} {path_id}  ·  {status}  ·  {step_count} 步"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("步数", step_count)
            c2.metric("发现页面", pages_discovered)
            c3.metric("生成用例", cases_generated)
            c4.metric("覆盖率", f"{coverage:.0f}%")

            st.caption(f"开始时间: {created}")

            # Progress bar
            st.progress(min(coverage / 100.0, 1.0))

            # Step details
            path_steps = steps_by_path.get(path_id, [])
            if path_steps:
                st.markdown("**执行步骤:**")
                for s in sorted(path_steps, key=lambda x: x.get("step_number", 0)):
                    num = s.get("step_number", "?")
                    action = s.get("action", "?")
                    element = s.get("element_text", "")[:60]
                    success = "✅" if s.get("success") else "❌"
                    st.markdown(f"  {success} **Step {num}**: `{action}` — {element}")


# ══════════════════════════════════════════════════════════════
# Rules Library
# ══════════════════════════════════════════════════════════════

def _render_rules():
    """Render rules library tab."""
    st.subheader("📏 规则库")

    try:
        from src.storage.experience_store import ExperienceStore
        store = ExperienceStore()
        rules = store._conn.execute(
            "SELECT * FROM exploration_rules ORDER BY hit_count DESC, success_rate DESC"
        ).fetchall()
        rules = [dict(r) for r in rules]
        store.close()
    except Exception:
        rules = []

    if not rules:
        st.info("暂无规则。完成探索后会自动提取最佳操作路径。")
        return

    # Search box
    query = st.text_input("搜索规则", placeholder="输入关键词搜索...", key="rule_search")
    if query:
        try:
            from src.storage.experience_store import ExperienceStore
            store = ExperienceStore()
            rules = store.search_rules(query, limit=20)
            store.close()
        except Exception:
            pass

    st.caption(f"共 {len(rules)} 条规则")

    for r in rules:
        with st.expander(f"[{r.get('page_pattern', '?')}] {r.get('description', '')[:50]}"):
            st.markdown(f"**类型**: {r.get('rule_type', '?')}")
            st.markdown(f"**页面模式**: {r.get('page_pattern', '?')}")
            st.markdown(f"**描述**: {r.get('description', '')}")
            st.markdown(f"**关键词**: {r.get('keywords', '无')}")
            st.markdown(f"**命中次数**: {r.get('hit_count', 0)} | **成功率**: {r.get('success_rate', 0):.0%}")
            st.markdown(f"**来源路径**: {r.get('source_paths', 'N/A')}")


# ══════════════════════════════════════════════════════════════
# Defect Patterns
# ══════════════════════════════════════════════════════════════

def _render_defect_patterns():
    """Render defect patterns tab."""
    st.subheader("🐛 缺陷模式")

    try:
        from src.storage.experience_store import ExperienceStore
        store = ExperienceStore()
        patterns = store._conn.execute(
            "SELECT * FROM defect_patterns ORDER BY occurrence_count DESC"
        ).fetchall()
        patterns = [dict(p) for p in patterns]
        store.close()
    except Exception:
        patterns = []

    if not patterns:
        st.info("暂无缺陷模式。探索中发现的失败模式会自动归纳。")
        return

    # Severity filter
    severity = st.selectbox("按严重等级筛选", ["全部", "P0", "P1", "P2", "P3"], key="defect_severity")
    if severity != "全部":
        patterns = [p for p in patterns if p.get("severity") == severity]

    st.caption(f"共 {len(patterns)} 个缺陷模式")

    for p in patterns:
        sev = p.get("severity", "P2")
        sev_color = {"P0": "red", "P1": "orange", "P2": "blue", "P3": "gray"}.get(sev, "blue")
        with st.expander(f":{sev_color}[{sev}] {p.get('pattern_name', '?')}"):
            st.markdown(f"**症状**: {p.get('symptom', '')}")
            st.markdown(f"**触发条件**: {p.get('trigger_condition', '')}")
            st.markdown(f"**出现次数**: {p.get('occurrence_count', 0)}")
            st.markdown(f"**示例 URL**: {p.get('sample_urls', 'N/A')}")
