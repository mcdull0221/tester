"""Explorer page v2 — exploratory testing with multi-source requirements."""
from __future__ import annotations
import streamlit as st
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def show():
    st.title("🔬 探索性测试")
    st.caption("AI 自主探索平台、理解功能、设计并执行测试")

    tab_explore, tab_map, tab_report = st.tabs([
        "🚀 新建探索", "🗺 探索地图", "📊 测试报告"
    ])

    with tab_explore:
        _show_explore_tab()

    with tab_map:
        _show_map_tab()

    with tab_report:
        _show_report_tab()


# ══════════════════════════════════════════════════════════════
# Tab 1: 新建探索
# ══════════════════════════════════════════════════════════════

def _show_explore_tab():
    st.subheader("新建探索")

    # Step 1: Requirement source
    st.markdown("**Step 1: 需求来源**")
    source = st.radio(
        "选择需求来源",
        ["📄 文件上传", "🔗 Stitch", "🎨 Figma", "🐱 Calicat"],
        horizontal=True,
        label_visibility="collapsed",
    )

    text_content = None
    mcp_url = None

    if source == "📄 文件上传":
        uploaded = st.file_uploader("上传需求文档", type=["txt", "md", "html"])
        if uploaded:
            text_content = uploaded.read().decode("utf-8", errors="replace")
            st.success(f"已上传: {uploaded.name} ({len(text_content)} 字符)")
    elif source == "🔗 Stitch":
        stitch_input = st.text_area(
            "Stitch 设计稿指令",
            height=150,
            placeholder="粘贴 Stitch 指令，例如：\n\n## Stitch Instructions\nGet the images and code for:\n## Project\nTitle: Page Hierarchy Generator\nID: 13341788498085832453\n## Screens:\n1. 新增网点管理页面\n    ID: 52478a39197b4759b974ef2b31b4896f\n2. 另一个页面\n    ID: abc123...",
            help="支持多个屏幕，每个屏幕一行，格式: 序号. 标题\\n    ID: hex_id",
        )

        stitch_key = os.getenv("STITCH_API_KEY", "")
        if stitch_key:
            st.success("✅ Stitch API Key 已配置")
        else:
            stitch_key = st.text_input("Stitch API Key", type="password",
                                        help="从 Stitch 设置中获取")

        if stitch_input and stitch_key:
            import re
            # Parse project ID
            pid_match = re.search(r'ID:\s*(\d{10,})', stitch_input)
            # Parse all screen IDs (32-char hex)
            screen_ids = re.findall(r'ID:\s*([a-f0-9]{32})', stitch_input)
            # Parse screen titles
            screen_titles = re.findall(r'\d+\.\s*(.+?)(?:\n|$)', stitch_input)

            if pid_match and screen_ids:
                project_id = pid_match.group(1)
                st.info(f"项目: {project_id} | 屏幕数: {len(screen_ids)}")

                if st.button("📥 获取 Stitch 设计稿", key="fetch_stitch"):
                    all_stitch_data = []
                    progress = st.progress(0)
                    for i, sid in enumerate(screen_ids):
                        title = screen_titles[i].strip() if i < len(screen_titles) else f"Screen {i+1}"
                        progress.progress((i + 1) / len(screen_ids))
                        st.write(f"  获取: {title} ({sid[:8]}...)")
                        try:
                            from src.integrations.stitch_client import fetch_screen_as_requirement
                            data = fetch_screen_as_requirement(project_id, sid, api_key=stitch_key)
                            all_stitch_data.append(data)
                        except Exception as e:
                            st.warning(f"  获取失败: {title} - {e}")
                    progress.progress(1.0)
                    st.session_state["stitch_data_list"] = all_stitch_data

                if "stitch_data_list" in st.session_state:
                    all_sd = st.session_state["stitch_data_list"]
                    if all_sd:
                        st.success(f"已获取 {len(all_sd)} 个屏幕")

                        # Show thumbnails in columns
                        cols = st.columns(min(len(all_sd), 3))
                        combined_content = ""
                        for i, sd in enumerate(all_sd):
                            with cols[i % 3]:
                                if sd.get("screenshot_path") and os.path.exists(sd["screenshot_path"]):
                                    st.image(sd["screenshot_path"], caption=sd["title"],
                                             width=300)
                                st.caption(sd["title"])
                                combined_content += sd.get("content", "") + "\n\n"

                        text_content = combined_content

                        # Show all design specs in expander
                        with st.expander("设计规格", expanded=False):
                            for sd in all_sd:
                                st.markdown(f"**{sd['title']}**")
                                st.markdown(sd.get("prompt", ""))
                                st.divider()
            elif not pid_match:
                st.warning("未找到项目 ID（格式: ID: 数字）")
            elif not screen_ids:
                st.warning("未找到屏幕 ID（格式: ID: 32位hex）")
        elif stitch_input and not stitch_key:
            st.warning("请配置 Stitch API Key")
    elif source == "🎨 Figma MCP":
        mcp_url = st.text_input("Figma 文件 URL", placeholder="https://www.figma.com/file/...")
    elif source == "🐱 Calicat":
        calicat_url = st.text_input(
            "Calicat 设计稿 URL",
            placeholder="https://www.calicat.cn/design/2061994077920542720?node-id=...",
            help="粘贴 Calicat 设计稿链接",
        )

        # Check token availability
        from src.integrations.calicat_client import _find_token, parse_file_id_from_url, parse_layer_id_from_url
        token = _find_token()
        if token:
            st.success("✅ Calicat Token 已配置")
        else:
            st.warning("未找到 Calicat Token。请运行: `npx -y mcp-remote@latest https://www.calicat.cn/mcp`")

        if calicat_url and token:
            file_id = parse_file_id_from_url(calicat_url)
            layer_id = parse_layer_id_from_url(calicat_url)

            if file_id:
                st.info(f"文件 ID: {file_id}" + (f" | 层级 ID: {layer_id[:8]}..." if layer_id else ""))
                st.warning("⚠️ 前置条件：请先在 Calicat 浏览器中打开此设计稿，然后点击获取")

                if st.button("📥 获取 Calicat 设计稿", key="fetch_calicat"):
                    with st.spinner("正在从 Calicat 获取设计数据..."):
                        try:
                            from src.integrations.calicat_client import get_meta_data, get_design_data, get_screenshots
                            from src.integrations.calicat_client import extract_requirements_from_design, get_page_list

                            # Get page list
                            pages = get_page_list(file_id, token)
                            st.write(f"页面数: {len(pages)}")

                            # Get design data
                            target_layer = layer_id or (pages[0]["layer_id"] if pages else "")
                            if target_layer:
                                design = get_design_data(file_id, target_layer, token)
                                requirements = extract_requirements_from_design(design)

                                # Get screenshots
                                screenshots = get_screenshots(file_id, [target_layer], token)

                                st.session_state["calicat_data"] = {
                                    "design": design,
                                    "requirements": requirements,
                                    "screenshots": screenshots,
                                    "pages": pages,
                                }
                            else:
                                st.warning("未找到可用的层级 ID")
                        except Exception as e:
                            st.error(f"获取失败: {e}（确认已在 Calicat 中打开文件）")
                        except Exception as e:
                            st.error(f"获取失败: {e}")

                if "calicat_data" in st.session_state:
                    cd = st.session_state["calicat_data"]
                    pages_list = cd.get("pages", [])
                    reqs = cd.get("requirements", {})
                    screenshots = cd.get("screenshots", [])

                    st.success(f"已获取 {len(pages_list)} 个页面")

                    # Show screenshots as thumbnails
                    if screenshots:
                        cols = st.columns(min(len(screenshots), 3))
                        for i, url in enumerate(screenshots[:3]):
                            with cols[i]:
                                st.image(url, width=300)

                    # Show extracted requirements
                    st.markdown(f"**UI 元素**: {reqs.get('element_count', 0)} 个")
                    st.markdown(f"**导航项**: {reqs.get('navigation', [])}")
                    st.markdown(f"**表单字段**: {reqs.get('form_fields', [])}")

                    # Build text content from design
                    design_text = f"Calicat 设计稿 ({len(pages_list)} 页面)\n\n"
                    design_text += f"导航: {', '.join(reqs.get('navigation', []))}\n"
                    design_text += f"表单字段: {', '.join(reqs.get('form_fields', []))}\n"
                    design_text += f"UI 元素数: {reqs.get('element_count', 0)}\n"
                    text_content = design_text
            else:
                st.warning("URL 中未找到文件 ID")
        elif calicat_url and not token:
            st.warning("请先配置 Calicat Token")

    # Step 2: Platform URL
    st.markdown("**Step 2: 平台 URL**")
    platform_url = st.text_input(
        "目标平台 URL",
        value="https://app.example.com",
        help="输入要测试的平台地址",
    )

    # Step 3: Config
    st.markdown("**Step 3: 探索配置**")
    col1, col2 = st.columns(2)
    with col1:
        depth = st.slider("探索深度", 1, 5, 3)
    with col2:
        max_pages = st.number_input("最大页面数", 10, 200, 50)

    # Start button
    if st.button("🚀 开始探索", type="primary", width="stretch"):
        if not platform_url:
            st.error("请输入平台 URL")
            return
        _run_exploration(platform_url, text_content, mcp_url, source, depth, max_pages)


def _run_exploration(url, text_content, mcp_url, source, depth, max_pages):
    """Run the full exploration pipeline."""
    import time
    import sys
    if sys.platform == 'win32':
        import asyncio
        if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
            asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    from src.explorers.requirement_parser import parse_requirement
    from src.storage.knowledge_graph_store import KnowledgeGraphStore

    auth_path = PROJECT_ROOT / "data" / "auth_state.json"

    # Phase 1: Parse requirements
    with st.status("🔍 解析需求...", expanded=True) as status:
        if text_content:
            req = parse_requirement(text_content=text_content)
            st.write(f"**需求来源**: {source}")
            st.write(f"**功能点**: {len(req.get('functional_points', []))} 个")
            for fp in req.get("functional_points", [])[:5]:
                st.write(f"  - {fp}")
        elif mcp_url:
            st.write(f"**MCP 来源**: {source}")
            st.write(f"**URL**: {mcp_url}")
            req = {"source": "mcp", "content": f"MCP: {mcp_url}", "functional_points": []}
        else:
            req = {"source": "none", "content": "", "functional_points": []}
        status.update(label="✅ 需求解析完成", state="complete")

    # Phase 2: Login
    with st.status("🔐 登录平台...", expanded=True) as status:
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        browser = pw.chromium.launch(headless=False)
        ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
        if auth_path.exists():
            try:
                ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
            except:
                pass
        context = browser.new_context(**ctx_kw)
        page = context.new_page()

        page.goto(url, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

        current_url = page.url
        if "/auth/login" in current_url or "/auth/qrcode-login" in current_url:
            # QR code page → navigate to slider login for auto-login
            if "/auth/qrcode-login" in current_url:
                login_url = url.split("#")[0] + "#/auth/login"
                st.write("检测到扫码登录页，切换到滑块登录...")
                page.goto(login_url, wait_until="load", timeout=15000)
                page.wait_for_timeout(2000)

            st.write("启动自动登录（滑块验证）...")
            from scripts.explore_utils import do_login
            if not do_login(page, context):
                st.error("自动登录失败，请检查账号密码")
                browser.close()
                pw.stop()
                return

        # Verify login succeeded
        page.goto(url, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
        if "/auth/login" in page.url or "/auth/qrcode-login" in page.url:
            st.error("登录后仍被重定向到登录页，登录可能失败")
            browser.close()
            pw.stop()
            return

        st.write("✅ 登录成功")
        status.update(label="✅ 登录完成", state="complete")

    # Phase 3: Explore pages
    with st.status("🔍 探索页面...", expanded=True) as status:
        progress = st.progress(0)
        from src.explorers.vision_explorer import VisionExplorer
        from src.explorers.test_designer import TestDesigner
        from scripts.explore_utils import close_any_dialog

        vision = VisionExplorer(headless=False)
        designer = TestDesigner()
        store = KnowledgeGraphStore(db_path=str(PROJECT_ROOT / "data" / "site_map.db"))

        # Discover sidebar links
        sidebar_links = page.evaluate("""() => {
            const links = [];
            document.querySelectorAll('li.vben-menu-item').forEach(el => {
                const text = el.innerText.trim().split('\\n')[0].trim();
                if (text && text.length < 30) links.push(text);
            });
            return links;
        }""")[:max_pages]

        st.write(f"发现 {len(sidebar_links)} 个侧边栏链接")
        pages_analyzed = 0
        all_results = []

        for i, link_text in enumerate(sidebar_links):
            progress.progress((i + 1) / len(sidebar_links))
            st.write(f"[{i+1}/{len(sidebar_links)}] {link_text}")

            try:
                # Click sidebar link
                loc = page.get_by_text(link_text, exact=False).first
                if not loc.is_visible():
                    continue
                loc.click()
                page.wait_for_timeout(2500)
                close_any_dialog(page, timeout=500)

                if "/auth/login" in page.url or "/auth/qrcode-login" in page.url:
                    st.write("  需要重新登录...")
                    page.goto(url, wait_until="load", timeout=15000)
                    page.wait_for_timeout(3000)
                    continue

                # Phase A: VL analysis — understand the page
                screenshot = page.screenshot()
                import base64
                screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")

                prompt = vision.build_analysis_prompt(page.url, [])
                analysis = vision.call_vl(screenshot_b64, prompt)

                if not analysis:
                    st.write(f"  ⚠️ VL 分析失败")
                    continue

                page_type = analysis.get("page_type", "unknown")
                elements = analysis.get("visible_elements", [])
                anomalies = analysis.get("anomalies", [])
                suggested = analysis.get("suggested_actions", [])
                summary = analysis.get("page_summary", "")

                store.add_page_node(
                    url=page.url, title=link_text, page_type=page_type,
                    element_count=len(elements),
                    depth_score=vision.calculate_depth_score(len(elements)),
                )

                # Phase B: Design cases — both requirement-guided and exploratory
                cases = designer.design_cases_from_snapshot(analysis, requirement=req)
                for case in cases:
                    km.knowledge_graph.add_test_case(
                        name=case.get("name", ""), priority=case.get("priority", "P1"),
                        source="exploration",
                        steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                        exploration_path=json.dumps([link_text], ensure_ascii=False),
                        page_url=page.url)

                # Phase C: Execute actions — actually interact with the page
                st.write(f"  📊 {page_type} | {len(elements)} 元素 | {len(cases)} 用例")
                exec_results = []

                for j, action in enumerate(suggested[:3], 1):
                    action_type = action.get("action", "")
                    target = action.get("target", "")
                    value = action.get("value", "")

                    # Skip unsupported action types
                    if action_type in ("drag", "debug", "scan"):
                        continue

                    action_dict = {"action": action_type, "target": target, "value": value}
                    result = executor.execute_action(action_dict)
                    success = result.get("success", False)
                    exec_results.append({"action": action_type, "target": target, "success": success})

                    if success:
                        st.write(f"    ✅ {action_type} → {target}")
                    else:
                        st.write(f"    ❌ {action_type} → {target}: {result.get('error', '')[:50]}")

                    # Recovery: close dialogs, navigate back if needed
                    close_any_dialog(page, timeout=1000)
                    wait_for_page_stable(page)
                    if page.url != url:
                        page.goto(url, wait_until="load", timeout=15000)
                        page.wait_for_timeout(2000)

                # Phase D: Record results
                exec_pass = sum(1 for r in exec_results if r["success"])
                exec_total = len(exec_results)
                req_cases = sum(1 for c in cases if c.get("requirement_ref"))
                all_results.append({
                    "page": link_text, "url": page.url, "type": page_type,
                    "elements": len(elements), "anomalies": len(anomalies),
                    "cases": len(cases), "req_guided": req_cases, "summary": summary,
                    "executed": exec_total, "exec_pass": exec_pass,
                })
                pages_analyzed += 1
                st.write(f"  → 执行 {exec_pass}/{exec_total} 成功")

            except Exception as e:
                st.write(f"  ❌ 错误: {str(e)[:60]}")

        status.update(label=f"✅ 探索完成: {pages_analyzed} 页面", state="complete")

    # Phase 4: Summary
    browser.close()
    pw.stop()
    store.close()

    st.divider()
    st.subheader("探索结果")

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("分析页面", pages_analyzed)
    total_cases = sum(r.get("cases", 0) for r in all_results)
    col2.metric("生成用例", total_cases)
    total_exec = sum(r.get("executed", 0) for r in all_results)
    total_pass = sum(r.get("exec_pass", 0) for r in all_results)
    col3.metric("执行操作", f"{total_pass}/{total_exec}")
    total_anomalies = sum(r.get("anomalies", 0) for r in all_results)
    col4.metric("发现异常", total_anomalies)

    if all_results:
        st.dataframe(
            [{"页面": r["page"], "类型": r["type"], "元素": r["elements"],
              "用例": r["cases"], "执行": f"{r.get('exec_pass',0)}/{r.get('executed',0)}",
              "异常": r["anomalies"]} for r in all_results],
            width="stretch",
        )

    # Show requirements used
    if text_content:
        with st.expander("📋 本次使用的需求内容", expanded=False):
            st.markdown(text_content[:2000])

        # Show requirement-guided vs exploratory breakdown
        if all_results:
            total_req_cases = sum(1 for r in all_results if r.get("req_guided", 0) > 0)
            total_explore_cases = sum(r.get("cases", 0) for r in all_results) - total_req_cases
            st.info(f"需求引导用例: {total_req_cases} | 探索性用例: {total_explore_cases}")

    st.success(f"探索完成！{pages_analyzed} 个页面已分析，{total_cases} 个用例已设计。")


# ══════════════════════════════════════════════════════════════
# Tab 2: 探索地图
# ══════════════════════════════════════════════════════════════

def _show_map_tab():
    st.subheader("探索地图")

    db_path = str(PROJECT_ROOT / "data" / "site_map.db")
    if not os.path.exists(db_path):
        st.info("暂无探索数据。请先在「新建探索」中运行一次探索。")
        return

    from src.storage.knowledge_graph_store import KnowledgeGraphStore
    store = KnowledgeGraphStore(db_path=db_path)
    pages = store.list_all_pages()
    store.close()

    if not pages:
        st.info("暂无页面数据")
        return

    # Stats
    col1, col2, col3 = st.columns(3)
    col1.metric("总页面", len(pages))
    types = {}
    for p in pages:
        t = p.get("page_type", "unknown")
        types[t] = types.get(t, 0) + 1
    col2.metric("已分析", sum(1 for p in pages if p.get("page_type") != "unknown"))
    col3.metric("类型数", len(types))

    # Type distribution
    if types:
        st.bar_chart(types)

    # Page list
    st.dataframe(
        [{"标题": p["title"], "类型": p["page_type"], "元素数": p["element_count"],
          "URL": p["url"][:60]} for p in pages],
        width="stretch",
    )


# ══════════════════════════════════════════════════════════════
# Tab 3: 测试报告
# ══════════════════════════════════════════════════════════════

def _show_report_tab():
    st.subheader("测试报告")

    reports_dir = PROJECT_ROOT / "data" / "exploration_results"
    reports = sorted(reports_dir.glob("*_execution_report.json"), reverse=True)

    if not reports:
        st.info("暂无执行报告。请先运行探索和用例执行。")
        return

    # Report selector
    report_names = [r.name for r in reports[:10]]
    selected = st.selectbox("选择报告", report_names)

    if selected:
        report_path = reports_dir / selected
        latest = json.loads(report_path.read_text(encoding="utf-8"))

        # Stats
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("总用例", latest.get("total_cases", 0))
        col2.metric("已执行", latest.get("executed", 0))
        col3.metric("通过", latest.get("passed", 0))
        col4.metric("通过率", latest.get("pass_rate", "N/A"))

        # Results table
        results = latest.get("results", [])
        if results:
            # Filters
            col_a, col_b = st.columns(2)
            with col_a:
                pri_filter = st.multiselect("按优先级", ["P0", "P1", "P2"], default=["P0", "P1", "P2"])
            with col_b:
                status_filter = st.multiselect("按状态", ["pass", "fail"], default=["pass", "fail"])

            filtered = [r for r in results
                       if r.get("priority", "P1") in pri_filter
                       and r.get("status", "pass") in status_filter]

            st.dataframe(
                [{"页面": r.get("page", ""), "用例": r.get("name", ""), "优先级": r.get("priority", ""),
                  "状态": "✅" if r.get("status") == "pass" else "❌"} for r in filtered],
                width="stretch",
            )

            # Export
            st.download_button(
                "📥 导出 JSON",
                json.dumps(latest, ensure_ascii=False, indent=2),
                file_name=f"report_{selected}",
                mime="application/json",
            )
