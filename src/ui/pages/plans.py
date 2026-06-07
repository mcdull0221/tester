"""Test Plan management page — create, list, run, and manage plans."""

import streamlit as st
import pandas as pd

from src.ui.components import section_header, status_badge


def show():
    st.title("📋 测试计划")

    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    from src.storage.plan_store import PlanStore
    from src.storage.case_store import CaseStore
    plan_store = PlanStore(db_path)
    case_store = CaseStore(db_path)

    try:
        # ── Tab layout ──────────────────────────────────
        tab_list, tab_create = st.tabs(["计划列表", "创建计划"])

        with tab_list:
            _render_plan_list(plan_store, case_store, db_path)

        with tab_create:
            _render_create_form(plan_store, case_store)

    finally:
        plan_store.close_connection()
        case_store.close()


def _render_plan_list(plan_store, case_store, db_path: str):
    """Render plan list table with actions."""
    # Filters
    col1, col2 = st.columns(2)
    with col1:
        status_filter = st.selectbox(
            "状态", ["全部", "待执行", "执行中", "已完成", "已关闭"],
            key="plan_status",
        )
    with col2:
        type_filter = st.selectbox(
            "类型", ["全部", "冒烟测试", "回归测试", "全量测试", "自定义"],
            key="plan_type",
        )

    # Load plans
    kwargs = {"limit": 50}
    if status_filter != "全部":
        kwargs["status"] = status_filter
    if type_filter != "全部":
        kwargs["plan_type"] = type_filter
    plans = plan_store.list_all(**kwargs)

    section_header(f"共 {len(plans)} 个计划")

    if not plans:
        st.info("暂无测试计划")
        return

    # Summary stats
    summary = plan_store.get_summary()
    cols = st.columns(5)
    cols[0].metric("总计", summary["total_plans"])
    cols[1].metric("待执行", summary["pending"])
    cols[2].metric("执行中", summary["running"])
    cols[3].metric("已完成", summary["completed"])
    cols[4].metric("已关闭", summary["closed"])

    # Execution browser
    plan_browser = st.selectbox(
        "执行浏览器", ["chromium", "firefox", "webkit", "edge"],
        index=0, key="plan_exec_browser",
    )
    plan_runner_type = st.selectbox(
        "执行模式",
        ["pokb", "midscene", "auto"],
        format_func=lambda x: {"pokb": "⚡ 闪电模式 (POKB)", "midscene": "👁️ AI 视觉模式 (Midscene)", "auto": "🔄 智能模式 (POKB → Midscene)"}[x],
        key="plan_runner_type",
        help="闪电模式: 零 LLM 成本 | AI 视觉: 适合 Canvas/频繁改版 | 智能模式: 先 POKB 后 AI 兜底",
    )

    st.divider()

    # Plan cards
    for p in plans:
        pid = p.get("plan_id", "")
        name = p.get("plan_name", "")
        ptype = p.get("plan_type", "")
        status = p.get("status", "")
        total = p.get("total_cases", 0)
        passed = p.get("passed_cases", 0)
        failed = p.get("failed_cases", 0)
        pass_rate = round(passed / max(total, 1) * 100, 1)
        cron = p.get("cron_expression", "")

        with st.expander(f"{name} ({pid}) — {status_badge(status)}", expanded=False):
            col_a, col_b, col_c, col_d = st.columns(4)
            col_a.metric("类型", ptype)
            col_b.metric("用例数", total)
            col_c.metric("通过/失败", f"{passed}/{failed}")
            col_d.metric("通过率", f"{pass_rate}%")
            if cron:
                st.caption(f"⏰ 定时: {cron}")
            if p.get("last_run_at"):
                st.caption(f"最近执行: {p['last_run_at'][:19]}")
            if p.get("remark"):
                st.caption(f"备注: {p['remark']}")

            # Actions
            col_act1, col_act2, col_act3, col_act4 = st.columns(4)
            with col_act1:
                if st.button("▶️ 执行", key=f"run_{pid}", use_container_width=True):
                    plan_runner = st.session_state.get("plan_runner_type", "pokb")
                    _execute_plan(pid, db_path, plan_store, plan_browser, plan_runner)
            with col_act2:
                if st.button("📊 报告", key=f"rpt_{pid}", use_container_width=True):
                    st.session_state["plan_for_report"] = pid
                    st.info("请到报告中心页面生成报告")
            with col_act3:
                if status == "待执行" and st.button("🗑️ 关闭", key=f"close_{pid}", use_container_width=True):
                    try:
                        plan_store.update_status(pid, "已关闭")
                        st.success("计划已关闭")
                        st.rerun()
                    except ValueError as e:
                        st.error(str(e))
            with col_act4:
                if cron and st.button("🕐 移除定时", key=f"rmcron_{pid}", use_container_width=True):
                    plan_store.update(pid, cron_expression="")
                    st.success("定时已移除")
                    st.rerun()


def _execute_plan(plan_id: str, db_path: str, plan_store, browser_type: str = "chromium", runner_type: str = "pokb"):
    """Execute a test plan via ExecutionScheduler."""
    from src.engines.execution_scheduler import ExecutionScheduler
    from src.utils.config import get_midscene_config

    progress = st.progress(0)
    status_text = st.empty()
    result_container = st.container()

    status_text.text("正在准备执行...")

    kwargs = dict(
        max_workers=2,
        headless=True,
        db_path=db_path,
        browser_type=browser_type,
        runner_type=runner_type,
    )
    if runner_type == "midscene":
        kwargs["midscene_config"] = get_midscene_config()

    scheduler = ExecutionScheduler(**kwargs)

    try:
        summary = scheduler.run_plan(plan_id)
        scheduler.close()

        progress.progress(1.0)
        status_text.empty()

        with result_container:
            if summary.total > 0:
                col_p, col_f, col_r = st.columns(3)
                col_p.metric("✅ 通过", summary.passed)
                col_f.metric("❌ 失败", summary.failed)
                col_r.metric("通过率", f"{summary.pass_rate:.1f}%")
                st.success(f"计划 {plan_id} 执行完成 ({summary.duration_ms}ms)")

                with st.expander("执行明细"):
                    for d in summary.details:
                        icon = "✅" if d.get("result") == "通过" else "❌"
                        st.text(f"{icon} {d.get('case_id')} — {d.get('result')}")
            else:
                st.warning("计划中没有用例")

    except Exception as e:
        st.error(f"执行失败: {e}")
    finally:
        try:
            scheduler.close()
        except Exception:
            pass


def _render_create_form(plan_store, case_store):
    """Render create plan form."""
    section_header("创建测试计划", "创建一个新的测试计划并添加用例")

    # ── Case selection OUTSIDE the form (must be reactive) ──
    st.markdown("**添加用例**")
    selection_mode = st.radio(
        "选择方式",
        ["按模块添加", "手动输入ID", "从已有计划复制"],
        horizontal=True,
        key="plan_selection_mode",
    )

    selected_case_ids: set = set()

    if selection_mode == "按模块添加":
        from src.ui.util import render_module_filter
        selected_module = render_module_filter(case_store, "plan_create", label="选择模块")

        if selected_module:
            mod_cases = case_store.get_by_module(selected_module)
            for c in mod_cases:
                selected_case_ids.add(c.case_id)
            st.caption(f"已选用例: {len(selected_case_ids)} 条 (模块: {selected_module})")
        else:
            st.caption("请选择模块")

    elif selection_mode == "手动输入ID":
        manual_ids = st.text_area(
            "输入用例编号 (每行一个或用逗号分隔)",
            placeholder="TC-20260523-0001\nTC-20260523-0002",
            key="plan_manual_ids",
        )
        if manual_ids:
            for item in manual_ids.replace(",", "\n").split("\n"):
                cid = item.strip()
                if cid and case_store.get(cid):
                    selected_case_ids.add(cid)
            st.caption(f"已选用例: {len(selected_case_ids)} 条")

    elif selection_mode == "从已有计划复制":
        existing = plan_store.list_all(limit=20)
        plan_options = {f"{p.get('plan_name', '')} ({p.get('plan_id', '')})": p for p in existing}
        if plan_options:
            selected_plan_label = st.selectbox("选择计划", [""] + list(plan_options.keys()), key="plan_src_select")
            if selected_plan_label:
                src_plan = plan_options[selected_plan_label]
                src_ids = src_plan.get("case_ids", [])
                if isinstance(src_ids, str):
                    import json
                    src_ids = json.loads(src_ids)
                for cid in src_ids:
                    selected_case_ids.add(cid)
                st.caption(f"已选用例: {len(selected_case_ids)} 条 (来源: {src_plan.get('plan_name')})")
        else:
            st.info("暂无已有计划")

    # Persist in session_state so form submit can access
    st.session_state["plan_selected_case_ids"] = list(selected_case_ids)

    # ── Plan metadata form ──
    with st.form("create_plan_form"):
        plan_name = st.text_input("计划名称 *", placeholder="如: 每日冒烟测试")
        col1, col2 = st.columns(2)
        with col1:
            plan_type = st.selectbox("计划类型", ["冒烟测试", "回归测试", "全量测试", "自定义"])
        with col2:
            trigger = st.selectbox("触发方式", ["手动", "定时", "CI触发"])

        remark = st.text_area("备注 (可选)", placeholder="计划说明...")

        submitted = st.form_submit_button("💾 保存计划", type="primary", use_container_width=True)

        if submitted:
            # Read selected ids from session_state (set by reactive logic above)
            final_ids = st.session_state.get("plan_selected_case_ids", [])
            if not plan_name:
                st.error("请输入计划名称")
            elif not final_ids:
                st.error("请添加至少一条用例")
            else:
                try:
                    plan_id = plan_store.insert(
                        plan_name=plan_name,
                        plan_type=plan_type,
                        case_ids=final_ids,
                        trigger_type=trigger,
                        created_by="WebUI",
                    )
                    st.success(f"计划创建成功: {plan_id}")
                    st.caption("切换到「计划列表」标签查看")
                except Exception as e:
                    st.error(f"创建失败: {e}")
