"""Defects page — Kanban-style defect tracking with AI diagnosis & acceptance."""

import streamlit as st
import pandas as pd

from src.ui.components import section_header, status_badge


def show():
    st.title("🐛 缺陷追踪")

    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    from src.storage.defect_store import DefectStore
    store = DefectStore(db_path)

    try:
        # ── Stats ────────────────────────────────────────
        open_count = store.count_open()
        all_defects = store.list_all()

        status_counts = {}
        severity_counts = {}
        for d in all_defects:
            s = d.get("status", "未知")
            status_counts[s] = status_counts.get(s, 0) + 1
            sev = d.get("severity", "未知")
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

        cols = st.columns(5)
        cols[0].metric("未关闭", open_count)
        cols[1].metric("已修复", status_counts.get("已修复", 0))
        cols[2].metric("待验收", status_counts.get("待验收", 0))
        cols[3].metric("已关闭", status_counts.get("已关闭", 0))
        cols[4].metric("严重", severity_counts.get("严重", 0), delta_color="inverse")

        # ── Filters ─────────────────────────────────────
        col1, col2, col3 = st.columns(3)
        with col1:
            status_filter = st.selectbox(
                "状态", ["全部", "新建", "已确认", "修复中", "已修复", "待验收", "已关闭"],
                key="defect_status",
            )
        with col2:
            severity_filter = st.selectbox(
                "严重度", ["全部", "严重", "一般", "轻微"], key="defect_severity"
            )
        with col3:
            search = st.text_input("搜索", placeholder="缺陷编号/标题/用例...", key="defect_search")

        # ── Filter ─────────────────────────────────────
        defects = all_defects
        if status_filter != "全部":
            defects = [d for d in defects if d.get("status") == status_filter]
        if severity_filter != "全部":
            defects = [d for d in defects if d.get("severity") == severity_filter]
        if search:
            q = search.lower()
            defects = [d for d in defects if (
                q in (d.get("bug_id", "") or "").lower()
                or q in (d.get("bug_title", "") or "").lower()
                or q in (d.get("case_id", "") or "").lower()
                or q in (d.get("assigned_to", "") or "").lower()
            )]

        section_header(f"共 {len(defects)} 条缺陷")

        if not defects:
            st.success("没有匹配的缺陷 🎉")
            return

        # ── Batch Actions ───────────────────────────────
        defect_labels = [
            f"{d.get('bug_id', '')} — {d.get('bug_title', '')[:40]} [{d.get('severity', '')}]"
            for d in defects
        ]
        selected_labels = st.multiselect(
            "批量选择缺陷",
            options=defect_labels,
            key="defect_multiselect",
            help="选择多条缺陷进行批量操作",
        )
        selected_ids = [label.split(" — ")[0] for label in selected_labels]

        if selected_ids:
            st.caption(f"已选 {len(selected_ids)} 条")
            col_batch1, col_batch2, col_batch3 = st.columns(3)
            with col_batch1:
                new_status_batch = st.selectbox(
                    "批量更改状态",
                    ["", "已确认", "修复中", "已修复", "已关闭"],
                    key="batch_status",
                )
            with col_batch2:
                batch_assignee = st.text_input(
                    "批量分配",
                    placeholder="输入处理人",
                    key="batch_assignee",
                )
            with col_batch3:
                if new_status_batch and st.button("✅ 执行批量更新", key="batch_apply", use_container_width=True):
                    _apply_batch(store, selected_ids, new_status_batch, batch_assignee, db_path)

        # ── Table ────────────────────────────────────────
        df_data = []
        for d in defects:
            df_data.append({
                "缺陷编号": d.get("bug_id", ""),
                "标题": d.get("bug_title", "")[:60],
                "严重度": d.get("severity", ""),
                "状态": status_badge(d.get("status", "")),
                "关联用例": d.get("case_id", ""),
                "处理人": d.get("assigned_to", "-"),
                "创建时间": str(d.get("created_at", ""))[:16],
            })

        df = pd.DataFrame(df_data)
        st.dataframe(df, use_container_width=True, hide_index=True)

        # ── Detail + Actions ─────────────────────────────
        selected = st.selectbox(
            "查看缺陷详情",
            [""] + [d.get("bug_id", "") for d in defects],
            key="defect_detail",
        )
        if selected:
            defect = store.get(selected)
            if defect:
                with st.expander(f"缺陷详情: {selected}", expanded=True):
                    col_info, col_detail = st.columns([1, 2])
                    with col_info:
                        st.json({
                            "缺陷编号": defect.get("bug_id"),
                            "标题": defect.get("bug_title"),
                            "严重度": defect.get("severity"),
                            "优先级": defect.get("priority"),
                            "状态": defect.get("status"),
                            "关联用例": defect.get("case_id"),
                            "执行ID": defect.get("exec_id"),
                            "修复人": defect.get("assigned_to", ""),
                            "TAPD ID": defect.get("tapd_id", "-"),
                            "创建时间": str(defect.get("created_at", "")),
                        })
                    with col_detail:
                        st.caption("描述")
                        st.text(defect.get("description", "无")[:500])
                        if defect.get("remark"):
                            st.caption("备注")
                            st.text(defect["remark"][:500])

                    # ── Status Flow Buttons ──────────────
                    _render_status_buttons(store, defect)

                    # ── Assignee Quick Edit ──────────────
                    col_as, col_btn = st.columns([3, 1])
                    with col_as:
                        new_assignee = st.text_input(
                            "处理人",
                            value=defect.get("assigned_to", ""),
                            key=f"assign_{selected}",
                            placeholder="输入处理人名称",
                        )
                    with col_btn:
                        if st.button("💾 分配", key=f"btn_assign_{selected}", use_container_width=True):
                            if new_assignee != defect.get("assigned_to", ""):
                                store.assign(selected, new_assignee)
                                st.success("处理人已更新")
                                st.rerun()

                    # ── AI Diagnosis ─────────────────────
                    _render_diagnosis(selected, defect, db_path)

                    # ── Acceptance ───────────────────────
                    _render_acceptance(selected, defect, db_path)

                    # ── TAPD Sync (single) ───────────────
                    _render_tapd_sync(selected, defect)

                    # ── Bitable Sync (single) ─────────────
                    _render_bitable_sync(selected, defect)

        # ── Batch Sync ──────────────────────────────────
        st.divider()
        section_header("外部同步")

        col_a, col_b, col_c = st.columns(3)
        with col_a:
            unsynced_count = sum(1 for d in all_defects if not d.get("tapd_id"))
            if st.button(
                f"📤 同步到 TAPD ({unsynced_count} 条未同步)",
                use_container_width=True,
                key="tapd_batch_sync",
            ):
                _batch_sync_tapd(all_defects, store)
        with col_b:
            unsynced_bt = sum(
                1 for d in all_defects
                if d.get("status") != "已关闭" and not d.get("bitable_record_id")
            )
            if st.button(
                f"📊 同步到多维表格 ({unsynced_bt} 条)",
                use_container_width=True,
                key="bitable_batch_sync",
            ):
                _batch_sync_bitable(all_defects, db_path)
        with col_c:
            if st.button("🔄 刷新列表", use_container_width=True, key="refresh_defects"):
                st.rerun()

    finally:
        store.close()


# ── Status Flow Buttons ──────────────────────────────────────

def _render_status_buttons(store, defect: dict):
    """Render status transition buttons based on current status."""
    bug_id = defect.get("bug_id", "")
    current = defect.get("status", "")

    from src.storage.defect_store import VALID_TRANSITIONS

    transitions = VALID_TRANSITIONS.get(current, [])

    if not transitions:
        st.caption("无可用状态流转")
        return

    st.caption(f"状态流转 (当前: {status_badge(current)})")

    cols = st.columns(len(transitions))
    for target, col in zip(transitions, cols):
        with col:
            icon_map = {
                "已确认": "👀", "修复中": "🔧", "已修复": "✅",
                "待验收": "🔍", "已关闭": "🔒", "新建": "🔄",
            }
            icon = icon_map.get(target, "➡️")
            if st.button(
                f"{icon} {target}",
                key=f"status_{bug_id}_{target}",
                use_container_width=True,
            ):
                try:
                    store.update_status(bug_id, target)
                    st.success(f"状态已更新: {current} → {target}")
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))


# ── AI Diagnosis ─────────────────────────────────────────────

def _render_diagnosis(bug_id: str, defect: dict, db_path: str):
    """Render AI diagnosis section for a defect."""
    st.divider()
    exec_id = defect.get("exec_id", "")

    if not exec_id:
        st.caption("🔍 AI 诊断: 无关联执行记录")
        return

    # Show diagnosis result if already in session state
    diag_key = f"diag_{bug_id}"
    if diag_key in st.session_state:
        result = st.session_state[diag_key]
        with st.container():
            st.success("📋 诊断结果:")
            st.markdown(f"""
            | 项目 | 结论 |
            |------|------|
            | 是否缺陷 | {'✅ 是' if result.is_bug else '❌ 否'} |
            | 根因 | {result.root_cause} |
            | 置信度 | {result.confidence:.0%} |
            | 建议 | {result.suggestion} |
            """)
            if st.button("🔄 重新诊断", key=f"redig_{bug_id}", use_container_width=True):
                del st.session_state[diag_key]
                st.rerun()
        return

    if st.button("🔍 AI 诊断", key=f"diag_btn_{bug_id}", use_container_width=True):
        with st.spinner("AI 正在分析失败原因..."):
            try:
                from src.agents.diagnostic import DiagnosticAgent
                agent = DiagnosticAgent()
                result = agent.diagnose(exec_id)
                st.session_state[diag_key] = result
                st.rerun()
            except Exception as e:
                st.error(f"诊断失败: {e}")


# ── Acceptance ───────────────────────────────────────────────

def _render_acceptance(bug_id: str, defect: dict, db_path: str):
    """Render acceptance verification section (only for 已修复 status)."""
    current = defect.get("status", "")
    if current != "已修复":
        return

    st.divider()

    acc_key = f"acc_{bug_id}"
    if acc_key in st.session_state:
        result = st.session_state[acc_key]
        icon = "✅" if result.accepted else "❌"
        st.info(f"{icon} 验收结果: {result.action_taken}")
        st.caption(f"备注: {result.note}")
        if result.rerun_results:
            for case_id, passed, dur in result.rerun_results:
                st.caption(f"  {'✅' if passed else '❌'} {case_id} ({dur}ms)")
        if st.button("🔄 重新验收", key=f"reacc_{bug_id}", use_container_width=True):
            del st.session_state[acc_key]
            st.rerun()
        return

    if st.button("✅ 验收修复", key=f"acc_btn_{bug_id}", type="primary", use_container_width=True):
        with st.spinner("正在重新执行用例验证修复..."):
            try:
                from src.agents.acceptance import AcceptanceAgent
                agent = AcceptanceAgent(db_path=db_path, headless=True)
                result = agent.accept(bug_id)
                st.session_state[acc_key] = result
                st.rerun()
            except Exception as e:
                st.error(f"验收失败: {e}")


# ── TAPD Sync ────────────────────────────────────────────────

def _render_tapd_sync(bug_id: str, defect: dict):
    """Render single-defect TAPD sync button."""
    tapd_id = defect.get("tapd_id", "")

    if tapd_id:
        st.caption(f"🔗 已同步 TAPD: {tapd_id}")
        return

    if st.button("📤 同步到 TAPD", key=f"tapd_{bug_id}", use_container_width=True):
        with st.spinner("同步到 TAPD..."):
            try:
                from src.integrations.tapd_client import TapdClient
                client = TapdClient()
                if not client.is_configured:
                    st.error("TAPD 未配置 (缺少 TAPD_API_USER / TAPD_API_PASSWORD / TAPD_WORKSPACE_ID)")
                    return

                tapd_id_result = client.create_bug(defect)
                if tapd_id_result:
                    from src.storage.defect_store import DefectStore
                    # Update tapd_id in store
                    from src.utils.config import load_config
                    from src.cli.util import resolve_db_path
                    import argparse
                    config = load_config()
                    args = argparse.Namespace(db=None)
                    db_path = resolve_db_path(args, config)
                    store2 = DefectStore(db_path)
                    try:
                        store2._conn.execute(
                            "UPDATE defects SET tapd_id = ? WHERE bug_id = ?",
                            (tapd_id_result, bug_id),
                        )
                        store2._conn.commit()
                    finally:
                        store2.close()
                    st.success(f"已同步到 TAPD: {tapd_id_result}")
                    st.rerun()
                else:
                    st.warning("TAPD 同步返回空结果，请检查配置。")
            except Exception as e:
                st.error(f"同步失败: {e}")


def _batch_sync_tapd(defects: list, store):
    """Batch sync unsynced defects to TAPD."""
    from src.integrations.tapd_client import TapdClient
    client = TapdClient()
    if not client.is_configured:
        st.error("TAPD 未配置")
        return

    unsynced = [d for d in defects if not d.get("tapd_id")]
    if not unsynced:
        st.info("所有缺陷已同步")
        return

    progress = st.progress(0)
    status_text = st.empty()
    synced = 0
    failed = 0

    for i, d in enumerate(unsynced):
        status_text.text(f"同步中: {i+1}/{len(unsynced)} — {d.get('bug_id')}")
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
    if synced > 0:
        st.success(f"批量同步完成: {synced} 条成功, {failed} 条失败")
    else:
        st.warning(f"同步失败: {failed} 条")


def _apply_batch(store, selected_ids: list, new_status: str, assignee: str, db_path: str):
    """Apply batch status update and assignment."""
    if not selected_ids:
        st.warning("请先勾选要操作的缺陷")
        return

    success = 0
    errors = 0
    for bid in selected_ids:
        try:
            store.update_status(bid, new_status)
            if assignee:
                store.assign(bid, assignee)
            success += 1
        except ValueError:
            errors += 1

    if success > 0:
        st.success(f"批量更新完成: {success} 条成功, {errors} 条失败")
        st.rerun()
    elif errors > 0:
        st.error(f"全部失败: {errors} 条。请检查状态流转是否合法。")


# ── Bitable Sync ─────────────────────────────────────────────

def _render_bitable_sync(bug_id: str, defect: dict):
    """Render single-defect Bitable sync button."""
    bitable_id = defect.get("bitable_record_id", "")

    if bitable_id:
        st.caption(f"📊 已同步多维表格: {bitable_id[:12]}***")
        return

    if st.button("📊 同步到多维表格", key=f"bt_sync_{bug_id}", use_container_width=True):
        with st.spinner("同步到多维表格..."):
            try:
                from src.integrations.feishu_app_client import FeishuAppClient
                from src.integrations.bitable_sync import BitableSyncService

                app = FeishuAppClient()
                if not app.is_configured:
                    st.error("飞书应用未配置 (缺少 FEISHU_APP_ID / FEISHU_APP_SECRET)")
                    return

                sync = BitableSyncService(app_client=app)
                if not sync.is_configured:
                    st.error("多维表格未配置 (缺少 BITABLE_APP_TOKEN / BITABLE_TABLE_ID)")
                    return

                record_id = sync.push_defect(bug_id)
                if record_id:
                    st.success(f"已同步到多维表格: {record_id[:12]}***")
                    st.rerun()
                else:
                    st.warning("同步返回空结果")
            except Exception as e:
                st.error(f"同步失败: {e}")


def _batch_sync_bitable(defects: list, db_path: str):
    """Batch sync defects to Bitable."""
    from src.integrations.feishu_app_client import FeishuAppClient
    from src.integrations.bitable_sync import BitableSyncService

    app = FeishuAppClient()
    if not app.is_configured:
        st.error("飞书应用未配置")
        return

    sync = BitableSyncService(app_client=app, db_path=db_path)
    if not sync.is_configured:
        st.error("多维表格未配置")
        return

    try:
        count = sync.push_all_open()
        if count > 0:
            st.success(f"已同步 {count} 条缺陷到多维表格")
            st.rerun()
        else:
            st.info("没有需要同步的缺陷")
    except Exception as e:
        st.error(f"批量同步失败: {e}")
