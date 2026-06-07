"""Knowledge Base page — search, POKB browser, and document upload management."""

import os
import tempfile
from pathlib import Path

import streamlit as st

from src.ui.components import section_header


def show():
    st.title("📚 知识库")

    from src.utils.config import load_config
    config = load_config()
    project_name = config.get("project", {}).get("name", "default")

    # ── Stats ────────────────────────────────────────
    try:
        from src.drivers.pokb import PageObjectKB
        from src.knowledge.doc_index_store import DocIndexStore
        from src.knowledge.knowledge_store import KnowledgeStore

        pokb = PageObjectKB()
        doc_store = DocIndexStore()
        kb = KnowledgeStore()

        health = pokb.get_health_summary()
        doc_count = doc_store.count()
        try:
            kb_stats = kb.get_collection_stats()
            chunk_count = kb_stats.get("chunk_count", 0)
        except Exception:
            chunk_count = 0

        cols = st.columns(4)
        cols[0].metric("POKB 条目", health.get("active_entries", 0))
        cols[1].metric("累计自愈", health.get("total_heals", 0))
        cols[2].metric("文档", doc_count)
        cols[3].metric("知识片段", chunk_count)

        pokb.close()
        kb.close()
        # Keep doc_store open for the rest of the page
    except Exception as e:
        st.warning(f"无法加载知识库统计: {e}")
        doc_store = None

    # ── Tab Layout ─────────────────────────────────────
    tab_search, tab_upload, tab_docs, tab_pokb = st.tabs([
        "🔍 搜索", "📤 上传文档", "📋 文档列表", "🗂️ POKB 浏览器",
    ])

    with tab_search:
        _render_search_tab()

    with tab_upload:
        _render_upload_tab(project_name, doc_store)

    with tab_docs:
        _render_document_list(project_name, doc_store)

    with tab_pokb:
        _render_pokb_tab()

    if doc_store:
        doc_store.close()


# ── Search Tab ────────────────────────────────────────────────

def _render_search_tab():
    """Render knowledge base search interface."""
    section_header("知识库搜索")

    query = st.text_input("搜索查询", placeholder="输入关键词搜索文档和页面元素...")

    if query:
        from src.knowledge.rag_engine import RAGEngine
        rag = RAGEngine()

        try:
            results = rag.search(query, top_k=5)

            if results:
                st.markdown(f"**搜索结果 ({len(results)} 条):**")
                for i, r in enumerate(results):
                    with st.expander(f"{i+1}. {r.get('title', 'Untitled')[:80]}"):
                        st.markdown(r.get("content", "")[:500])
                        st.caption(f"来源: {r.get('source', 'N/A')} | 得分: {r.get('score', 0):.3f}")
            else:
                st.info("未找到匹配结果")
        except Exception as e:
            st.warning(f"搜索失败: {e}")
        finally:
            rag.close()


# ── Upload Tab ────────────────────────────────────────────────

def _render_upload_tab(project_name: str, doc_store):
    """Render document upload interface."""
    section_header("上传文档", "上传需求文档、设计稿、测试规范等到知识库")

    col1, col2 = st.columns(2)
    with col1:
        module_name = st.text_input(
            "模块名称 (可选)",
            placeholder="如: 登录模块、支付模块",
            key="kb_upload_module",
            help="用于按模块检索和过滤",
        )
    with col2:
        upload_project = st.text_input(
            "项目名称",
            value=project_name,
            key="kb_upload_project",
        )

    uploaded_files = st.file_uploader(
        "选择文档文件",
        type=["md", "txt", "pdf", "docx", "html", "htm", "xlsx", "xmind"],
        accept_multiple_files=True,
        key="kb_file_uploader",
        help="支持 Markdown、纯文本、PDF、Word、HTML、Excel、XMind 格式",
    )

    if not uploaded_files:
        st.info("请选择要上传的文档文件。支持批量上传。")
        return

    st.caption(f"已选择 {len(uploaded_files)} 个文件:")

    for f in uploaded_files:
        st.caption(f"  • {f.name} ({_format_size_file(f.size)})")

    if st.button("🚀 开始导入", type="primary", use_container_width=True, key="kb_start_import"):
        _ingest_files(uploaded_files, upload_project, module_name)


def _ingest_files(uploaded_files, project_name: str, module_name: str):
    """Ingest uploaded files into the knowledge base."""
    from src.knowledge.ingestion_pipeline import IngestionPipeline

    progress = st.progress(0)
    status_text = st.empty()
    results = []

    pipeline = IngestionPipeline()

    for i, uploaded in enumerate(uploaded_files):
        status_text.text(f"正在处理: {uploaded.name} ({i+1}/{len(uploaded_files)})")

        # Save to temp file
        suffix = Path(uploaded.name).suffix
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(uploaded.read())
            tmp_path = tmp.name

        try:
            result = pipeline.ingest_file(
                Path(tmp_path),
                project_name=project_name,
                module_name=module_name if module_name else None,
            )
            results.append({
                "filename": uploaded.name,
                "doc_id": result.get("doc_id", ""),
                "chunks": result.get("chunk_count", 0),
                "status": result.get("status", "imported"),
            })
        except Exception as e:
            results.append({
                "filename": uploaded.name,
                "doc_id": "",
                "chunks": 0,
                "status": "error",
                "error": str(e),
            })
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass

        progress.progress((i + 1) / len(uploaded_files))

    status_text.empty()
    progress.progress(1.0)

    # Show results
    imported = sum(1 for r in results if r["status"] in ("imported", "already_imported"))
    errors = sum(1 for r in results if r["status"] == "error")
    dupes = sum(1 for r in results if r["status"] == "already_imported")

    if errors == 0:
        msg = f"✅ 导入完成: {imported} 个文件"
        if dupes > 0:
            msg += f" ({dupes} 个已存在，跳过)"
        st.success(msg)
    else:
        st.warning(f"导入完成: {imported} 成功, {errors} 失败")

    with st.expander("导入详情", expanded=True):
        for r in results:
            if r["status"] == "imported":
                st.caption(f"✅ {r['filename']} → {r['doc_id']} ({r['chunks']} 片段)")
            elif r["status"] == "already_imported":
                st.caption(f"⏭️ {r['filename']} → {r['doc_id']} (已存在)")
            else:
                st.caption(f"❌ {r['filename']} → {r.get('error', '未知错误')}")


# ── Document List Tab ─────────────────────────────────────────

def _render_document_list(project_name: str, doc_store):
    """Render document list with delete functionality."""
    section_header("已导入文档")

    if doc_store is None:
        st.info("文档索引存储未初始化")
        return

    try:
        docs = doc_store.list_by_project(project_name)
    except Exception:
        docs = []

    if not docs:
        st.info("暂无已导入的文档。切换到「上传文档」标签导入。")
        return

    st.caption(f"共 {len(docs)} 个文档")

    for doc in docs:
        doc_id = doc.get("doc_id", "")
        title = doc.get("doc_title", "")
        doc_type = doc.get("doc_type", "")
        source = doc.get("source_file", "")
        chunks = doc.get("chunk_count", 0)
        chars = doc.get("char_count", 0)
        imported_at = str(doc.get("imported_at", ""))[:16]

        col_info, col_del = st.columns([5, 1])
        with col_info:
            st.markdown(
                f"**{title}** ({doc_type}) — {chunks} 片段, "
                f"{_format_size_file(chars)} — {imported_at}"
            )
            st.caption(f"  ID: {doc_id} | 来源: {source}")
        with col_del:
            if st.button("🗑️", key=f"del_doc_{doc_id}", help="删除此文档"):
                try:
                    # Also delete from KnowledgeStore (ChromaDB)
                    try:
                        from src.knowledge.knowledge_store import KnowledgeStore
                        kb = KnowledgeStore()
                        kb.delete_document(doc_id)
                        kb.close()
                    except Exception:
                        pass

                    doc_store.delete(doc_id)
                    st.success(f"文档 '{title}' 已删除")
                    st.rerun()
                except Exception as e:
                    st.error(f"删除失败: {e}")


# ── POKB Tab ──────────────────────────────────────────────────

def _render_pokb_tab():
    """Render Page Object Knowledge Base browser with vision crawl."""
    section_header("POKB 页面对象库")

    try:
        from src.drivers.pokb import PageObjectKB
        pokb = PageObjectKB()

        # ── Vision crawl section ──
        with st.expander("👁️ 视觉爬取 (自动发现页面元素)", expanded=False):
            col_url, col_name = st.columns([3, 2])
            with col_url:
                crawl_url = st.text_input(
                    "页面 URL",
                    value="http://localhost:8501/",
                    placeholder="http://localhost:8501/#/cases",
                    key="pokb_crawl_url",
                    help="要爬取的页面地址，支持完整 URL 或相对路径",
                )
            with col_name:
                crawl_name = st.text_input(
                    "页面名称 (可选)",
                    placeholder="如: 用例管理",
                    key="pokb_crawl_name",
                    help="留空则自动推断",
                )

            col_btn, col_status = st.columns([1, 3])
            with col_btn:
                if st.button("🔍 开始爬取", type="primary", use_container_width=True, key="pokb_crawl_btn"):
                    _run_vision_crawl(crawl_url, crawl_name)

        st.divider()

        entries = pokb.list_recent(limit=50)

        if entries:
            st.markdown(f"**最近条目 ({len(entries)}):**")
            for entry in entries[:20]:
                source_badge = "👁️" if entry.get('source') == 'vision_crawler' else "🤖"
                st.markdown(
                    f"- {source_badge} **{entry.get('element_name', '')}** → "
                    f"`{entry.get('primary_selector', '')}` "
                    f"({entry.get('page_name', '')})"
                )

            if len(entries) > 20:
                st.caption(f"... 还有 {len(entries) - 20} 条")
        else:
            st.info("POKB 中没有条目。执行测试后自动收录页面元素，或使用视觉爬取。")
        pokb.close()
    except Exception:
        pass


def _run_vision_crawl(url: str, name: str):
    """Execute vision crawl and show results."""
    from src.utils.config import get_midscene_config

    mc = get_midscene_config()
    if not mc.get('api_key'):
        st.error("未配置 Midscene API Key，请在设置页面配置")
        return

    progress = st.progress(0)
    status_text = st.empty()
    status_text.text(f"正在爬取: {url} ...")

    try:
        from src.drivers.pokb_vision_crawler import VisionCrawler
        crawler = VisionCrawler(midscene_config=mc, headless=True)
        po_ids = crawler.crawl_page(url, name)

        progress.progress(1.0)
        status_text.empty()

        if po_ids:
            st.success(f"✅ 发现并注册 {len(po_ids)} 个页面元素")
            with st.expander("查看详情"):
                for pid in po_ids:
                    st.caption(f"• {pid}")
        else:
            st.warning("⚠️ 未发现任何可交互元素 (可能页面加载失败或无需交互的元素)")
    except Exception as e:
        progress.progress(1.0)
        status_text.empty()
        st.error(f"爬取失败: {e}")


# ── Helpers ──────────────────────────────────────────────────

def _format_size_file(size_bytes: int) -> str:
    """Format bytes to human-readable string."""
    if size_bytes == 0:
        return "0 B"
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"
