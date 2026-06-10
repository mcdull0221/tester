"""AI Generation page — unified generation + review workflow."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.ui.components import section_header


def _attr(obj, name: str, default=""):
    """Get attribute from either a dataclass object or dict."""
    if hasattr(obj, name):
        return getattr(obj, name, default)
    if isinstance(obj, dict):
        return obj.get(name, default)
    return default


SCOPE_LABELS: dict[str, str] = {
    "core_happy_path": "仅核心正向流程",
    "positive_boundary_exception": "正向 + 关键边界 + 主要异常",
    "full_coverage": "全场景覆盖（正常/边界/异常/并发/权限）",
}


def _get_store():
    """Lazily create and return a CaseStore."""
    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    from src.storage.case_store import CaseStore
    return CaseStore(db_path)


def show():
    st.title("🤖 AI 生成")

    store = _get_store()

    try:
        tab1, tab2 = st.tabs(["🚀 生成用例", "✅ 评审用例"])

        # ══════════════════════════════════════════════════
        # Tab 1: Generate
        # ══════════════════════════════════════════════════
        with tab1:
            section_header("AI 生成测试用例", "上传需求文档或输入URL，自动分析并生成测试用例")

            # ── 生成模式选择 ──
            gen_mode = st.radio(
                "生成模式",
                ["UI 用例", "API 用例"],
                horizontal=True,
                key="gen_mode",
                help="UI 用例: 基于页面交互生成; API 用例: 基于 Swagger 文档生成接口测试",
            )

            # ── Project name ──
            project_name = st.text_input(
                "项目名称 *",
                placeholder="如 示例平台",
                key="generation_project",
                help="生成的用例所属模块将自动添加项目名前缀，如「示例平台/编辑设备名称」",
            )

            # ── Coverage scope ──
            scope_key = st.radio(
                "测试覆盖范围",
                options=list(SCOPE_LABELS.keys()),
                format_func=lambda k: SCOPE_LABELS[k],
                index=1,  # default: positive_boundary_exception
                horizontal=True,
                key="generation_scope",
            )

            # ── Input source selector ──
            input_sources = st.multiselect(
                "输入来源（可多选）",
                options=["上传文件", "URL获取", "MCP连接"],
                default=["上传文件"],
                key="gen_input_sources",
                help="选择一种或多种输入来源，平台将综合分析所有来源的内容生成测试用例",
            )

            file_texts: list[str] = []
            urls: list[str] = []
            mcp_inputs: dict[str, str] = {}

            # ── Source 1: File Upload ──
            if "上传文件" in input_sources:
                with st.expander("📎 上传文件（md · docx · pdf · html · txt · xlsx · xmind）", expanded=True):
                    uploaded_files = st.file_uploader(
                        "选择文件",
                        type=["md", "docx", "pdf", "html", "htm", "txt", "xlsx", "xmind"],
                        accept_multiple_files=True,
                        key="gen_file_uploader",
                        help="支持 Markdown、Word、PDF、HTML、纯文本、Excel、XMind 格式",
                    )
                    if uploaded_files:
                        from src.parsers.parser_registry import ParserRegistry
                        import tempfile
                        import os as _os

                        registry = ParserRegistry()

                        for uf in uploaded_files:
                            ext = _os.path.splitext(uf.name)[1].lower()
                            if ext == ".txt":
                                try:
                                    content = uf.read().decode("utf-8")
                                except UnicodeDecodeError:
                                    uf.seek(0)
                                    content = uf.read().decode("gbk", errors="replace")
                                file_texts.append(f"[文件: {uf.name}]\n{content}")
                                with st.chat_message("assistant"):
                                    st.markdown(f"✅ **{uf.name}** — {len(content)} 字符（纯文本）")
                                continue

                            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tmp:
                                tmp.write(uf.read())
                                tmp_path = tmp.name

                            from pathlib import Path as _Path
                            try:
                                parsed = registry.parse_file(_Path(tmp_path))
                                file_texts.append(f"[文件: {uf.name}]\n{parsed.content}")
                                with st.chat_message("assistant"):
                                    st.markdown(f"✅ **{uf.name}** — {len(parsed.content)} 字符")
                            except Exception as e:
                                try:
                                    with open(tmp_path, "r", encoding="utf-8") as tf:
                                        content = tf.read()
                                    file_texts.append(f"[文件: {uf.name}]\n{content}")
                                    with st.chat_message("assistant"):
                                        st.markdown(f"⚠️ **{uf.name}** — 解析器失败，已作为纯文本读取 ({len(content)} 字符)")
                                except Exception:
                                    st.error(f"❌ {uf.name}: 无法解析 ({e})")
                            finally:
                                try:
                                    _os.unlink(tmp_path)
                                except OSError:
                                    pass

            # ── Source 2: URL Fetch ──
            if "URL获取" in input_sources:
                with st.expander("🔗 URL获取（自动抓取页面内容）", expanded=False):
                    st.caption("输入链接地址，每行一个。支持墨刀原型、接口文档、需求文档等页面。")
                    url_input = st.text_area(
                        "需求链接",
                        placeholder="https://modao.cc/app/...\nhttps://api-docs.example.com/...",
                        height=80,
                        key="gen_urls",
                        help="系统会自动抓取页面内容并提取文本",
                    )
                    if url_input.strip():
                        urls = [u.strip() for u in url_input.strip().split("\n") if u.strip()]

            # ── Source 3: MCP Connection ──
            if "MCP连接" in input_sources:
                with st.expander("🔌 MCP连接（读取设计平台内容）", expanded=True):
                    st.caption("选择已配置的 MCP 平台，粘贴链接或导出信息，系统将自动读取设计内容。")
                    try:
                        from src.utils.mcp_loader import mcp_loader as _mcp_loader

                        available_mcps = _mcp_loader.available_platforms()
                    except Exception:
                        available_mcps = []

                    if not available_mcps:
                        st.warning("⚠️ 未检测到已配置的 MCP 服务器。请在项目设置中配置 Stitch、Figma 或 Calicat MCP。")
                    else:
                        selected_mcps = st.multiselect(
                            "选择 MCP 平台",
                            options=available_mcps,
                            key="gen_mcp_platforms",
                            help=f"已配置: {', '.join(available_mcps)}",
                        )

                        mcp_hints = {
                            "stitch": "粘贴 Stitch 导出的项目+屏幕信息（含 Project ID 和 Screen ID）",
                            "figma": "粘贴 Figma 链接 (figma.com/design/...?node-id=...)",
                            "calicat": "粘贴 Calicat 链接 (calicat.cn/design/...?node-id=...)",
                        }

                        for mcp_name in selected_mcps:
                            hint = mcp_hints.get(mcp_name, f"输入 {mcp_name} 的链接或资源标识")
                            user_input = st.text_area(
                                f"{mcp_name} 输入",
                                placeholder=hint,
                                height=100,
                                key=f"mcp_input_{mcp_name}",
                                help=f"支持 {mcp_name} 的链接、资源名或导出文本",
                            )
                            if user_input.strip():
                                mcp_inputs[mcp_name] = user_input.strip()

            # ── API 用例生成的两阶段流程 ──
            if gen_mode == "API 用例":
                # 阶段一：解析文档
                if st.button("🚀 开始解析接口文档", type="primary", width="stretch", key="btn_parse_api"):
                    if not project_name:
                        st.error("请输入项目名称")
                    elif not uploaded_files:
                        st.error("请上传 API 文档")
                    else:
                        # 解析并保存到 session_state
                        try:
                            from src.parsers.swagger_parser import SwaggerMarkdownParser
                            import tempfile, os

                            parser = SwaggerMarkdownParser()
                            endpoints = []

                            for uf in uploaded_files:
                                uf.seek(0)
                                with tempfile.NamedTemporaryFile(
                                    delete=False, suffix=uf.name.split(".")[-1],
                                    mode="wb",
                                ) as tmp:
                                    tmp.write(uf.read())
                                    tmp_path = tmp.name
                                try:
                                    spec = parser.parse_endpoints(Path(tmp_path))
                                    endpoints.extend([e.to_dict() for e in spec.endpoints])
                                except Exception as e:
                                    st.warning(f"解析 {uf.name} 失败: {e}")
                                finally:
                                    os.unlink(tmp_path)

                            if endpoints:
                                st.session_state["api_endpoints"] = endpoints
                                st.session_state["api_project_name"] = project_name
                                st.rerun()
                            else:
                                st.warning("未从文档中解析到接口定义")
                        except Exception as e:
                            st.error(f"解析失败: {e}")

                # 阶段二：已解析，显示配置和生成界面
                elif "api_endpoints" in st.session_state:
                    endpoints = st.session_state["api_endpoints"]
                    project_name = st.session_state.get("api_project_name", project_name)

                    from src.storage.api_case_store import ApiCaseStore
                    from src.agents.api_case_generator import ApiCaseGenerator

                    api_case_store = ApiCaseStore()
                    api_gen = ApiCaseGenerator(api_case_store)

                    api_base_url = st.text_input(
                        "API 基地址",
                        value="https://api.example.com",
                        key="gen_api_base_url",
                    )

                    st.info(f"📋 共解析到 {len(endpoints)} 个接口")

                    # 展示接口列表
                    with st.expander("查看解析到的接口列表"):
                        for ep in endpoints[:20]:
                            st.write(f"  `{ep['method']}` {ep['path']} — {ep.get('summary', '')[:40]}")
                        if len(endpoints) > 20:
                            st.write(f"  ... 共 {len(endpoints)} 个（仅显示前 20 个）")

                    # 限制生成数量
                    if len(endpoints) <= 1:
                        max_endpoints = len(endpoints)
                    else:
                        max_endpoints = st.slider(
                            "最多生成几个接口的用例",
                            min_value=1, max_value=min(20, len(endpoints)),
                            value=min(5, len(endpoints)),
                            key="gen_api_max_ep",
                        )

                    col1, col2 = st.columns(2)
                    with col1:
                        generate_clicked = st.button("🤖 开始生成接口用例", type="primary", key="gen_api_start")
                    with col2:
                        if st.button("🔄 重新解析文档", key="btn_reparse_api"):
                            del st.session_state["api_endpoints"]
                            st.rerun()

                    if generate_clicked:
                        all_cases = []

                        progress = st.progress(0, text="准备生成...")
                        for i, ep in enumerate(endpoints[:max_endpoints]):
                            progress.progress(
                                i / max_endpoints,
                                text=f"正在生成第 {i+1}/{max_endpoints} 个接口: {ep.get('path', '')}",
                            )
                            try:
                                cases = api_gen.from_swagger_endpoint(
                                    module=project_name,
                                    endpoint=ep,
                                    base_url=api_base_url,
                                    project_name=project_name,
                                )
                                all_cases.extend(cases)
                            except Exception as e:
                                st.warning(f"接口 {ep.get('path', '')} 生成失败: {e}")

                        progress.progress(1.0, text="生成完成！")

                        if all_cases:
                            st.session_state["api_generated_cases"] = all_cases
                            st.rerun()

                    # 展示已生成的结果 + 保存按钮（独立于 generate_clicked）
                    if "api_generated_cases" in st.session_state:
                        all_cases = st.session_state["api_generated_cases"]
                        st.success(f"共生成 {len(all_cases)} 条接口测试用例")

                        # 按模块统计
                        modules = {}
                        for c in all_cases:
                            modules[c.module] = modules.get(c.module, 0) + 1
                        st.write("**模块分布**:", " | ".join(f"{k}: {v}" for k, v in modules.items()))

                        # 展示结果
                        for case in all_cases:
                            with st.expander(f"[{case.method}] {case.api_url} — {case.remark[:30] if case.remark else ''}"):
                                st.write(f"**用例编号**: {case.case_no}")
                                st.write(f"**模块**: {case.module}")
                                st.write(f"**预期状态码**: {case.expected_status}")
                                st.write(f"**预期返回**: {case.expected_body[:100]}..." if len(case.expected_body) > 100 else f"**预期返回**: {case.expected_body}")
                                if case.json_params and case.json_params != "{}":
                                    st.write(f"**JSON 参数**: `{case.json_params[:100]}`")
                                if case.remark:
                                    st.write(f"**备注**: {case.remark}")

                        # 保存按钮（独立于生成按钮，不会因重渲染丢失）
                        col_save, col_clear = st.columns(2)
                        with col_save:
                            if st.button("💾 确认保存全部用例", key="gen_api_save_all"):
                                case_ids = api_gen.save_cases(all_cases, project_name=project_name)
                                st.success(f"已保存 {len(case_ids)} 条接口用例到数据库")
                                # 清理 session_state
                                for key in ["api_endpoints", "api_generated_cases"]:
                                    if key in st.session_state:
                                        del st.session_state[key]
                                st.rerun()
                        with col_clear:
                            if st.button("🗑 丢弃生成结果", key="gen_api_discard"):
                                del st.session_state["api_generated_cases"]
                                st.rerun()

            # ── Generate Button（非 API 模式） ──
            elif st.button("🚀 开始分析并生成", type="primary", width="stretch", key="btn_generate"):
                file_text = "\n\n".join(file_texts)
                has_files = bool(file_text.strip())
                has_urls = bool(urls)
                has_mcp = bool(mcp_inputs)

                if not project_name:
                    st.error("请输入项目名称")
                elif not has_files and not has_urls and not has_mcp:
                    st.error("请至少选择一种输入来源并提供内容")

                else:
                    # ── Pre-check: modao.cc URLs will use browser rendering ──
                    from src.agents.requirement_reviewer import RequirementReviewAgent

                    if urls:
                        modao_urls = [u for u in urls if RequirementReviewAgent._is_modao_url(u)]
                        if modao_urls:
                            st.info(
                                f"🔍 检测到 {len(modao_urls)} 个墨刀原型链接，"
                                f"将使用浏览器渲染获取页面内容（可能需要几秒）。"
                            )

                    try:
                        from src.agents.case_generator import CaseGenerationAgent
                        from src.knowledge.knowledge_store import KnowledgeStore
                        from src.knowledge.rag_engine import RAGEngine
                        from src.knowledge.embedding_provider import create_embedding_provider

                        embedder = create_embedding_provider()
                        kb = KnowledgeStore(embedding_provider=embedder)
                        rag_engine = RAGEngine(kb, top_k=8, similarity_threshold=0.0)

                        review_agent = RequirementReviewAgent(rag_engine=rag_engine)
                        case_agent = CaseGenerationAgent(case_store=store)

                        # ── Collect MCP content (load here so it shows in spinner) ──
                        mcp_contents: list[str] = []
                        if has_mcp:
                            from src.utils.mcp_loader import mcp_loader as _mcp_loader

                            for mcp_name, user_input in mcp_inputs.items():
                                with st.spinner(f"🔌 正在从 {mcp_name} 读取设计内容..."):
                                    content = _mcp_loader.load(mcp_name, user_input)
                                    mcp_contents.append(f"[MCP来源: {mcp_name}]\n{content}")

                        # ── Build merged requirement text ──
                        merged_parts: list[str] = []
                        if has_files:
                            merged_parts.append(file_text)
                        if mcp_contents:
                            merged_parts.append("\n\n---\n\n".join(mcp_contents))
                        merged_text = "\n\n---\n\n".join(merged_parts) if merged_parts else None

                        # Step 1: Review requirement → extract modules
                        with st.spinner("🔍 正在分析需求文档，提取模块..."):
                            review_result = review_agent.review(
                                module_name=project_name,
                                requirement_text=merged_text,
                                urls=urls if urls else None,
                            )

                        # ── Block: no usable content found ──
                        if review_result.error and not has_files and not has_mcp:
                            st.error(
                                f"❌ 未能获取到有效的需求内容\n\n"
                                f"{review_result.overall_assessment}\n\n"
                                "请提供有效的需求文档（上传文件或输入可访问的 URL）。"
                            )
                            kb.close()
                            st.stop()

                        extracted_modules = review_result.extracted_modules

                        # Step 2: Show review summary
                        modules_display = ", ".join(extracted_modules) if extracted_modules else project_name
                        st.info(f"📋 识别到模块: **{modules_display}** | 覆盖范围: **{SCOPE_LABELS[scope_key]}**")

                        # Step 3: Generate cases
                        with st.spinner(f"🚀 正在为「{modules_display}」生成测试用例..."):
                            gen_result = case_agent.generate(
                                module_names=extracted_modules if extracted_modules else project_name,
                                scope=scope_key,
                                project_name=project_name,
                                context=merged_text if merged_text else None,
                                requirement_review=review_result,
                            )

                        # Store results in session
                        st.session_state["gen_result"] = gen_result
                        st.session_state["gen_result_case_ids"] = gen_result.case_ids

                        # Show results
                        if gen_result.status == "success" and gen_result.case_ids:
                            st.success(f"✅ 成功生成 **{len(gen_result.case_ids)}** 条用例！")
                            st.info("💡 请在「✅ 评审用例」标签页中审核生成的用例。")

                            from src.ui.util import render_case_detail
                            for cid in gen_result.case_ids:
                                case = store.get(cid)
                                if case:
                                    render_case_detail(case, expanded=False)
                        elif gen_result.status == "partial":
                            st.warning(
                                f"⚠️ 部分成功: **{len(gen_result.case_ids)}** 条已保存。"
                                f"{gen_result.error or ''}"
                            )
                            from src.ui.util import render_case_detail
                            for cid in gen_result.case_ids:
                                case = store.get(cid)
                                if case:
                                    render_case_detail(case, expanded=False)
                        else:
                            st.error(f"❌ 生成失败: {gen_result.error or '请检查 AI 配置或需求文档内容。'}")

                        kb.close()

                    except Exception as e:
                        st.error(f"生成失败: {e}")

            # Show last generation results if available (survives rerun)
            elif st.session_state.get("gen_result") and st.session_state.get("gen_result_case_ids"):
                gen_result = st.session_state["gen_result"]
                if gen_result.case_ids:
                    st.success(f"📌 上次生成: **{len(gen_result.case_ids)}** 条用例")
                    st.info("💡 请在「✅ 评审用例」标签页中审核生成的用例。")

        # ══════════════════════════════════════════════════
        # Tab 2: Review
        # ══════════════════════════════════════════════════
        with tab2:
            section_header("评审待审用例", "审核 AI 生成的测试用例：通过 / 编辑 / 重新生成 / 废弃")

            try:
                pending = store.list_all(review_status="待评审", limit=50)

                if not pending:
                    st.info("🎉 暂无待评审用例。在「🚀 生成用例」标签页生成用例后，它们会出现在这里。")
                else:
                    st.markdown(f"**{len(pending)} 条待评审用例**")

                    from src.ui.util import render_case_detail

                    # Sort by case_id ascending
                    pending = sorted(pending, key=lambda c: _attr(c, "case_id", ""))

                    for case in pending:
                        case_id = _attr(case, "case_id", "")
                        if not case_id:
                            continue

                        st.divider()

                        # Show case detail
                        render_case_detail(case, expanded=False)

                        # ── Action buttons row ──
                        col_a, col_b, col_c, col_d = st.columns(4)

                        with col_a:
                            if st.button("✅ 通过", key=f"approve_{case_id}", width="stretch"):
                                store.update_review(case_id, "评审通过", reviewer="WebUI")
                                st.success(f"{case_id} 评审通过！")
                                st.rerun()

                        with col_b:
                            edit_key = f"edit_expanded_{case_id}"
                            if st.button("✏️ 需修改", key=f"edit_{case_id}", width="stretch"):
                                st.session_state[edit_key] = not st.session_state.get(edit_key, False)
                                st.rerun()

                        with col_c:
                            regen_key = f"regen_expanded_{case_id}"
                            if st.button("🔄 不通过", key=f"regen_{case_id}", width="stretch"):
                                st.session_state[regen_key] = not st.session_state.get(regen_key, False)
                                st.rerun()

                        with col_d:
                            if st.button("🗑️ 废弃", key=f"discard_{case_id}", width="stretch"):
                                store.delete(case_id)
                                st.warning(f"{case_id} 已废弃")
                                st.rerun()

                        # ── Inline edit form (shown when "需修改" is clicked) ──
                        if st.session_state.get(edit_key, False):
                            with st.container():
                                st.markdown("---")
                                st.markdown("#### ✏️ 编辑用例")

                                import json as _json

                                # Parse current steps for display
                                current_steps = _attr(case, "test_steps", "")
                                if hasattr(current_steps, "__iter__") and not isinstance(current_steps, str):
                                    current_steps = _json.dumps(
                                        [
                                            {
                                                "step": getattr(s, "step", i + 1),
                                                "action": getattr(s, "action", ""),
                                                "data": getattr(s, "data", ""),
                                                "expected": getattr(s, "expected", ""),
                                            }
                                            for i, s in enumerate(current_steps)
                                        ],
                                        ensure_ascii=False,
                                        indent=2,
                                    )
                                elif isinstance(current_steps, str):
                                    try:
                                        _json.loads(current_steps)
                                    except (ValueError, TypeError):
                                        current_steps = "[]"

                                col_f1, col_f2 = st.columns(2)
                                with col_f1:
                                    new_test_item = st.text_input(
                                        "测试项",
                                        value=_attr(case, "test_item", ""),
                                        key=f"edit_item_{case_id}",
                                    )
                                    new_priority = st.selectbox(
                                        "优先级",
                                        options=["P0", "P1", "P2", "P3"],
                                        index=["P0", "P1", "P2", "P3"].index(_attr(case, "priority", "P2")),
                                        key=f"edit_pri_{case_id}",
                                    )
                                with col_f2:
                                    new_module_path = st.text_input(
                                        "所属模块",
                                        value=_attr(case, "module_path", ""),
                                        key=f"edit_mod_{case_id}",
                                    )

                                new_preconditions = st.text_area(
                                    "前置条件",
                                    value=_attr(case, "preconditions", ""),
                                    height=60,
                                    key=f"edit_pre_{case_id}",
                                )
                                new_target_url = st.text_input(
                                    "目标地址",
                                    value=_attr(case, "target_url", ""),
                                    placeholder="留空则从前置条件自动推断",
                                    key=f"edit_turl_{case_id}",
                                )
                                new_expected = st.text_area(
                                    "预期结果",
                                    value=_attr(case, "expected_result", ""),
                                    height=60,
                                    key=f"edit_exp_{case_id}",
                                )
                                # ── Inline step editor (table form) ──
                                import pandas as _pd

                                st.markdown("**测试步骤:**")
                                try:
                                    step_data = _json.loads(current_steps)
                                except (ValueError, TypeError):
                                    step_data = []
                                if not isinstance(step_data, list):
                                    step_data = []

                                # Build editable table rows
                                step_rows = []
                                for i, s in enumerate(step_data):
                                    step_rows.append({
                                        "步骤": s.get("step", i + 1),
                                        "操作": s.get("action", ""),
                                        "测试数据": s.get("data", ""),
                                        "预期结果": s.get("expected", ""),
                                    })

                                if step_rows:
                                    step_df = _pd.DataFrame(step_rows)
                                    edited_df = st.data_editor(
                                        step_df,
                                        width="stretch",
                                        hide_index=True,
                                        num_rows="dynamic",
                                        key=f"edit_steps_table_{case_id}",
                                        column_config={
                                            "步骤": st.column_config.NumberColumn(width="small"),
                                            "操作": st.column_config.TextColumn(width="large"),
                                            "测试数据": st.column_config.TextColumn(width="medium"),
                                            "预期结果": st.column_config.TextColumn(width="large"),
                                        },
                                    )
                                    new_steps = _json.dumps(
                                        [
                                            {"step": int(r.get("步骤", i + 1)),
                                             "action": str(r.get("操作", "")),
                                             "data": str(r.get("测试数据", "")),
                                             "expected": str(r.get("预期结果", ""))}
                                            for i, r in edited_df.iterrows()
                                        ],
                                        ensure_ascii=False,
                                        indent=2,
                                    )
                                else:
                                    st.caption("暂无步骤，请保存后可添加。")
                                    new_steps = current_steps

                                col_save1, col_save2 = st.columns(2)
                                with col_save1:
                                    if st.button("💾 保存修改", key=f"save_edit_{case_id}", type="primary", width="stretch"):
                                        try:
                                            from src.storage.case_model import TestStep, TestCase

                                            parsed_steps = _json.loads(new_steps)
                                            steps = [
                                                TestStep(
                                                    step=s.get("step", i + 1),
                                                    action=s.get("action", ""),
                                                    data=s.get("data", ""),
                                                    expected=s.get("expected", ""),
                                                )
                                                for i, s in enumerate(parsed_steps)
                                            ]

                                            updated_case = TestCase(
                                                case_id=case_id,
                                                test_item=new_test_item,
                                                priority=new_priority,
                                                preconditions=new_preconditions,
                                                expected_result=new_expected,
                                                test_steps=steps,
                                                module_path=new_module_path,
                                                sub_function=_attr(case, "sub_function", ""),
                                                case_type=_attr(case, "case_type", "功能测试"),
                                                status=_attr(case, "status", "启用"),
                                                review_status="评审通过",
                                                version=_attr(case, "version", "v1.0"),
                                                remark=_attr(case, "remark", ""),
                                                scenario_type=_attr(case, "scenario_type", ""),
                                                target_url=new_target_url.strip(),
                                            )
                                            if store.update(updated_case):
                                                store.update_review(case_id, "评审通过", reviewer="WebUI")
                                                st.success(f"{case_id} 已保存并通过评审！")
                                                st.session_state[edit_key] = False
                                                st.rerun()
                                            else:
                                                st.error("保存失败，用例可能已被删除。")
                                        except Exception as e:
                                            st.error(f"保存失败: {e}")
                                with col_save2:
                                    if st.button("取消", key=f"cancel_edit_{case_id}", width="stretch"):
                                        st.session_state[edit_key] = False
                                        st.rerun()

                        # ── Regenerate input (shown when "不通过" is clicked) ──
                        if st.session_state.get(regen_key, False):
                            with st.container():
                                st.markdown("---")
                                st.markdown("#### 🔄 重新生成用例")

                                direction = st.text_area(
                                    "修改方向",
                                    placeholder="例：需要增加边界校验场景、补充异常流程测试、去掉冗余的正向用例...",
                                    height=80,
                                    key=f"regen_dir_{case_id}",
                                )

                                col_r1, col_r2 = st.columns(2)
                                with col_r1:
                                    if st.button("🔄 确认重新生成", key=f"do_regen_{case_id}", type="primary", width="stretch"):
                                        if not direction.strip():
                                            st.error("请输入修改方向")
                                        else:
                                            try:
                                                from src.agents.case_generator import CaseGenerationAgent
                                                agent = CaseGenerationAgent(case_store=store)

                                                # Determine project_name from module_path
                                                mp = _attr(case, "module_path", "")
                                                proj = mp.split("/")[0] if "/" in mp else ""

                                                with st.spinner("正在重新生成..."):
                                                    result = agent.regenerate_case(
                                                        case_id=case_id,
                                                        direction=direction.strip(),
                                                        project_name=proj,
                                                    )

                                                if result.status == "success" and result.case_ids:
                                                    st.success(f"✅ 已重新生成: {', '.join(result.case_ids)}")
                                                    st.session_state[regen_key] = False
                                                    from src.ui.util import render_case_detail
                                                    for new_id in result.case_ids:
                                                        new_case = store.get(new_id)
                                                        if new_case:
                                                            render_case_detail(new_case, expanded=False)
                                                    st.rerun()
                                                else:
                                                    st.error(f"重新生成失败: {result.error or '未知错误'}")
                                            except Exception as e:
                                                st.error(f"重新生成失败: {e}")
                                with col_r2:
                                    if st.button("取消", key=f"cancel_regen_{case_id}", width="stretch"):
                                        st.session_state[regen_key] = False
                                        st.rerun()

            finally:
                pass  # store closed by outer try/finally

    finally:
        store.close()

    # ── API Key Status ──
    st.divider()
    import os
    has_llm = bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("OPENAI_API_KEY"))
    if has_llm:
        st.success("✅ AI 服务可用")
    else:
        st.warning("⚠️ 未配置 LLM API Key，AI 功能使用 Stub 模式")
