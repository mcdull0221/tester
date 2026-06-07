"""External integrations page — TAPD, Feishu, and MCP connector management."""

import streamlit as st

from src.ui.components import section_header


def show():
    st.title("🔗 外部集成")

    # ── TAPD Integration ──────────────────────────────
    _render_tapd_card()

    st.divider()

    # ── Feishu Integration ────────────────────────────
    _render_feishu_card()

    st.divider()

    # ── MCP Connectors ────────────────────────────────
    _render_mcp_card()


def _render_tapd_card():
    """Render TAPD integration card."""
    st.subheader("🐼 TAPD 集成")

    from src.integrations.tapd_client import TapdClient

    client = TapdClient()

    col_status, col_config = st.columns([1, 3])
    with col_status:
        if client.is_configured:
            st.success("🟢 已连接")
        else:
            st.error("🔴 未配置")
            st.caption("设置 TAPD_API_USER, TAPD_API_PASSWORD, TAPD_WORKSPACE_ID 环境变量")

    with col_config:
        if client.is_configured:
            st.caption(f"API 用户: {client._api_user[:8]}***")
            st.caption(f"工作空间: {client._workspace_id}")

    col_fetch, col_push, col_list = st.columns(3)
    with col_fetch:
        if st.button("📥 拉取缺陷", key="tapd_fetch", use_container_width=True,
                     disabled=not client.is_configured):
            _tapd_fetch_bugs(client)
    with col_push:
        if st.button("📤 批量推送", key="tapd_push", use_container_width=True,
                     disabled=not client.is_configured):
            _tapd_push_bugs()
    with col_list:
        if st.button("📋 查看远程", key="tapd_list", use_container_width=True,
                     disabled=not client.is_configured):
            _tapd_list_bugs(client)


def _tapd_fetch_bugs(client):
    """Fetch bugs from TAPD."""
    with st.spinner("从 TAPD 拉取缺陷..."):
        try:
            bugs = client.list_bugs(limit=50)
            if bugs:
                st.success(f"拉取到 {len(bugs)} 条 TAPD 缺陷")
                with st.expander("远程缺陷列表", expanded=True):
                    for b in bugs[:20]:
                        tapd_id = b.get("id", "") or b.get("Bug", {}).get("id", "")
                        title = b.get("title", "") or b.get("Bug", {}).get("title", "")
                        status = b.get("status", "") or b.get("Bug", {}).get("status", "")
                        st.caption(f"  • [{tapd_id}] {title[:60]} — {status}")
            else:
                st.info("未找到远程缺陷")
        except Exception as e:
            st.error(f"拉取失败: {e}")


def _tapd_push_bugs():
    """Push all unsynced local defects to TAPD."""
    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    from src.storage.defect_store import DefectStore
    from src.integrations.tapd_client import TapdClient

    store = DefectStore(db_path)
    client = TapdClient()

    try:
        all_defects = store.list_all()
        unsynced = [d for d in all_defects if not d.get("tapd_id")]

        if not unsynced:
            st.info("没有待同步的缺陷")
            return

        progress = st.progress(0)
        status_text = st.empty()
        synced = 0
        failed = 0

        for i, d in enumerate(unsynced):
            status_text.text(f"推送中: {i+1}/{len(unsynced)} — {d.get('bug_id')}")
            try:
                tapd_id = client.create_bug(d)
                if tapd_id:
                    store._conn.execute(
                        "UPDATE defects SET tapd_id = ? WHERE bug_id = ?",
                        (tapd_id, d.get("bug_id")),
                    )
                    store._conn.commit()
                    synced += 1
                else:
                    failed += 1
            except Exception:
                failed += 1
            progress.progress((i + 1) / len(unsynced))

        status_text.empty()
        st.success(f"推送完成: {synced} 条成功, {failed} 条失败")
    finally:
        store.close()


def _tapd_list_bugs(client):
    """List remote TAPD bugs."""
    with st.spinner("查询 TAPD..."):
        try:
            bugs = client.list_bugs(limit=20)
            if bugs:
                for b in bugs[:10]:
                    tapd_id = b.get("id", "") or b.get("Bug", {}).get("id", "")
                    title = b.get("title", "") or b.get("Bug", {}).get("title", "")
                    status = b.get("status", "") or b.get("Bug", {}).get("status", "")
                    st.caption(f"  • [{tapd_id}] {title[:60]} — {status}")
            else:
                st.info("无远程缺陷")
        except Exception as e:
            st.error(f"查询失败: {e}")


def _render_feishu_card():
    """Render Feishu integration card with Webhook + App + Bitable sections."""
    st.subheader("🐦 飞书集成")

    from src.integrations.feishu_client import FeishuNotifier

    notifier = FeishuNotifier()

    # ── Section 1: Webhook Notification ──────────────────
    st.markdown("#### 📢 Webhook 通知")
    col_status, col_config = st.columns([1, 3])
    with col_status:
        if notifier.is_configured:
            st.success("🟢 已配置")
        else:
            st.error("🔴 未配置")
            st.caption("设置 FEISHU_WEBHOOK_URL 环境变量")

    with col_config:
        if notifier.is_configured:
            url = notifier._url or ""
            masked = url[:40] + "***" if len(url) > 40 else url
            st.caption(f"Webhook: {masked}")

    # Notification templates info
    with st.expander("📊 通知模板说明", expanded=False):
        st.caption("• **bug_created** — 执行失败创建缺陷时自动推送（含交互按钮）")
        st.caption("• **bug_resolved** — 缺陷验收通过时自动推送")
        st.caption("• **acceptance_failed** — 验收失败时自动推送")
        st.caption("• **test_plan_complete** — 计划执行完成时自动推送")
        st.info("💡 飞书通知仅在真实执行失败创建缺陷时自动触发。")

    st.divider()

    # ── Section 2: Feishu App (interactive cards) ────────
    st.markdown("#### 🔗 飞书应用（交互卡片）")
    from src.integrations.feishu_app_client import FeishuAppClient

    app_client = FeishuAppClient()

    col_app_status, col_app_info = st.columns([1, 3])
    with col_app_status:
        if app_client.is_configured:
            st.success("🟢 已配置")
        else:
            st.warning("⚫ 未配置")
            st.caption("设置 FEISHU_APP_ID, FEISHU_APP_SECRET")

    with col_app_info:
        if app_client.is_configured:
            st.caption(f"App ID: {app_client._app_id[:12]}***")
            st.caption("💡 运行 `python run.py feishu-listen` 启动事件监听")
        else:
            st.caption("获取方式: [飞书开放平台](https://open.feishu.cn) → 企业自建应用")
            st.caption("需要权限: im:message, im:message:send_as_bot")

    # Daemon hint
    if app_client.is_configured:
        st.info(
            "🚀 **启动交互监听**: `python run.py feishu-listen`\n\n"
            "启动后可接收飞书卡片按钮点击和 Bitable 变更事件。"
        )

    st.divider()

    # ── Section 3: Bitable (多维表格) ─────────────────────
    st.markdown("#### 📊 多维表格同步")
    import os

    bitable_configured = bool(
        app_client.is_configured
        and os.getenv("BITABLE_APP_TOKEN")
        and os.getenv("BITABLE_TABLE_ID")
    )

    col_bt_status, col_bt_info = st.columns([1, 3])
    with col_bt_status:
        if bitable_configured:
            st.success("🟢 已配置")
        else:
            st.warning("⚫ 未配置")
            st.caption("设置 BITABLE_APP_TOKEN, BITABLE_TABLE_ID")

    with col_bt_info:
        if bitable_configured:
            st.caption(f"Base: {os.getenv('BITABLE_APP_TOKEN', '')[:20]}***")
            st.caption(f"Table: {os.getenv('BITABLE_TABLE_ID', '')[:20]}***")
        else:
            st.caption("在飞书中创建多维表格，URL 格式: base/{token}?table={id}")

    if bitable_configured:
        col_sync, col_schema = st.columns(2)
        with col_sync:
            if st.button("🔄 同步全部未关闭缺陷", key="bt_sync_all",
                         use_container_width=True):
                with st.spinner("同步中..."):
                    try:
                        from src.integrations.bitable_sync import BitableSyncService
                        sync = BitableSyncService(app_client=app_client)
                        count = sync.push_all_open()
                        st.success(f"已同步 {count} 条缺陷")
                    except Exception as e:
                        st.error(f"同步失败: {e}")
        with col_schema:
            if st.button("📋 初始化表格列", key="bt_schema",
                         use_container_width=True):
                with st.spinner("创建列..."):
                    try:
                        from src.integrations.bitable_sync import BitableSyncService
                        sync = BitableSyncService(app_client=app_client)
                        if sync.ensure_table_schema():
                            st.success("Schema 已就绪")
                        else:
                            st.error("Schema 创建失败")
                    except Exception as e:
                        st.error(f"操作失败: {e}")


def _render_mcp_card():
    """Render MCP connector management card."""
    st.subheader("🔌 MCP 设计平台连接器")

    try:
        from src.mcp_connectors.base_connector import MCPConnectorRegistry
        from src.utils.config import get_mcp_config

        registry = MCPConnectorRegistry()
        mcp_cfg = get_mcp_config()

        names = registry.list_names()

        if not names:
            st.info("无已注册 MCP 连接器")
            return

        for name in names:
            connector = registry.get(name)
            cfg = mcp_cfg.get(name, {})
            is_enabled = cfg.get("enabled", False)
            server_url = cfg.get("server_url", "")

            with st.expander(f"{'🟢' if is_enabled else '⚫'} {name.upper()}", expanded=False):
                col_a, col_b = st.columns(2)
                col_a.metric("状态", "启用" if is_enabled else "禁用")
                col_b.metric("服务地址", server_url[:40] if server_url else "—")

                st.caption(f"类型: {'Stub' if 'Stub' in type(connector).__name__ else 'Real'}")

                col_sync, col_proj = st.columns(2)
                with col_sync:
                    if st.button(f"🔄 同步", key=f"mcp_sync_{name}", use_container_width=True):
                        with st.spinner(f"同步 {name}..."):
                            try:
                                from src.mcp_connectors.sync_pipeline import MCPSyncPipeline
                                pipeline = MCPSyncPipeline()
                                result = pipeline.sync(name, "default")
                                st.success(f"{name} 同步完成")
                                if hasattr(result, "pokb_count"):
                                    st.caption(f"POKB: {result.pokb_count}, KB: {result.kb_count}")
                            except Exception as e:
                                st.error(f"同步失败: {e}")
                with col_proj:
                    if st.button(f"📋 项目列表", key=f"mcp_proj_{name}", use_container_width=True):
                        try:
                            projects = connector.list_projects()
                            if projects:
                                for p in projects[:10]:
                                    st.caption(f"  • {p}")
                            else:
                                st.info("无项目")
                        except Exception as e:
                            st.error(f"获取失败: {e}")

    except ImportError as e:
        st.info(f"MCP 模块未加载: {e}")
    except Exception as e:
        st.warning(f"MCP 状态加载失败: {e}")
