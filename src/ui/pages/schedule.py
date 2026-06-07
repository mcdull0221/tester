"""Schedule management page — manage cron-based test plan execution."""

from datetime import datetime, timezone

import streamlit as st

from src.ui.components import section_header, status_badge


def show():
    st.title("⏰ 定时执行")

    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    # ── Scheduler Status Banner ──────────────────────────
    _render_scheduler_banner(db_path)

    # ── Scheduled Plans Table ────────────────────────────
    _render_scheduled_plans(db_path)

    # ── Add Schedule Form ────────────────────────────────
    _render_add_schedule_form(db_path)


# ── Scheduler Status & Control ──────────────────────────────

def _render_scheduler_banner(db_path: str):
    """Render scheduler status banner with start/stop controls."""
    scheduler = st.session_state.get("scheduler")

    is_running = scheduler is not None and scheduler.is_running if scheduler else False

    col_status, col_config = st.columns([2, 3])

    with col_status:
        if is_running:
            st.success("🟢 调度器运行中")
            st.caption("定时器正在后台监控计划执行")
        else:
            st.info("🔴 调度器已停止")
            st.caption("启动后可自动按 Cron 表达式执行计划")

    with col_config:
        if is_running:
            if st.button("⏹️ 停止调度器", type="primary", key="sched_stop", use_container_width=True):
                try:
                    scheduler.stop()
                    st.session_state["scheduler"] = None
                    st.success("调度器已停止")
                    st.rerun()
                except Exception as e:
                    st.error(f"停止失败: {e}")
        else:
            col_a, col_b, col_c, col_d = st.columns([2, 1, 1, 1])

            # Poll interval
            poll_interval = col_a.number_input(
                "轮询间隔 (秒)",
                min_value=10, max_value=600, value=60, step=10,
                key="sched_poll",
                help="调度器每隔多少秒检查一次是否有计划到期",
            )

            # Workers
            workers = col_b.number_input(
                "并发数",
                min_value=1, max_value=8, value=2,
                key="sched_workers",
            )

            # Headless
            headless = col_c.toggle(
                "无头", value=True,
                key="sched_headless",
            )

            # Start button
            if col_d.button("▶️ 启动", type="primary", key="sched_start", use_container_width=True):
                from src.engines.cron_scheduler import CronScheduler

                sched = CronScheduler(
                    db_path=db_path,
                    poll_interval=poll_interval,
                    max_workers=workers,
                    headless=headless,
                )
                try:
                    sched.start()
                    st.session_state["scheduler"] = sched
                    st.success(f"调度器已启动 (轮询间隔: {poll_interval}s, {workers} workers)")
                    st.rerun()
                except Exception as e:
                    st.error(f"启动失败: {e}")

    st.divider()


# ── Scheduled Plans Table ────────────────────────────────────

def _render_scheduled_plans(db_path: str):
    """Render table of plans that have cron expressions set."""
    from src.storage.plan_store import PlanStore

    section_header("定时计划列表", "已配置定时执行的测试计划")

    store = PlanStore(db_path)
    try:
        all_plans = store.list_all(limit=100)
        scheduled = [p for p in all_plans if p.get("cron_expression", "").strip()]

        if not scheduled:
            st.info("暂无定时计划。在下方为计划添加 Cron 表达式。")
            return

        st.caption(f"共 {len(scheduled)} 个定时计划")

        for plan in scheduled:
            pid = plan.get("plan_id", "")
            name = plan.get("plan_name", "")
            cron_expr = plan.get("cron_expression", "")
            status = plan.get("status", "")
            next_run = plan.get("next_run_at", "")

            # Validate cron
            from src.engines.cron_scheduler import parse_cron
            is_valid = parse_cron(cron_expr)

            with st.expander(
                f"{name} ({pid}) — `{cron_expr}` — {status_badge(status)}",
                expanded=False,
            ):
                col1, col2, col3, col4 = st.columns(4)
                col1.metric("Cron 表达式", cron_expr)
                col2.metric("当前匹配", "✅ 是" if is_valid else "❌ 否")
                col3.metric("下次执行", next_run[:19] if next_run else "—")
                col4.metric("计划状态", status)

                # Action buttons
                col_a, col_b, col_c = st.columns(3)
                with col_a:
                    new_cron = st.text_input(
                        "修改 Cron",
                        value=cron_expr,
                        key=f"edit_cron_{pid}",
                        placeholder="0 9 * * 1-5",
                    )
                with col_b:
                    if st.button("💾 更新", key=f"upd_cron_{pid}", use_container_width=True):
                        from src.engines.cron_scheduler import parse_cron as pc
                        if new_cron.strip() and not pc(new_cron.strip()):
                            st.warning("Cron 表达式当前不匹配，但已保存。")
                        store.update(pid, cron_expression=new_cron.strip())
                        st.success("定时配置已更新")
                        st.rerun()
                with col_c:
                    if st.button("🗑️ 移除定时", key=f"rm_cron_{pid}", use_container_width=True):
                        store.update(pid, cron_expression="", next_run_at="")
                        st.success("定时已移除")
                        st.rerun()
    finally:
        store.close_connection()


# ── Add Schedule Form ────────────────────────────────────────

def _render_add_schedule_form(db_path: str):
    """Render form for adding cron expressions to plans."""
    from src.storage.plan_store import PlanStore

    section_header("添加定时", "为已有计划配置 Cron 表达式")

    store = PlanStore(db_path)
    try:
        all_plans = store.list_all(limit=100)
        # Only show plans without cron
        manual_plans = [p for p in all_plans if not p.get("cron_expression", "").strip()]

        if not manual_plans:
            st.info("所有计划都已配置定时。")
            return

        with st.form("add_schedule_form"):
            # Plan selector
            plan_options = {
                f"{p.get('plan_name', '')} ({p.get('plan_id', '')})": p
                for p in manual_plans
            }
            selected_label = st.selectbox(
                "选择计划",
                [""] + list(plan_options.keys()),
                key="sched_plan_select",
            )

            # Cron input
            st.markdown("**Cron 表达式** (分 时 日 月 周)")
            cron_expr = st.text_input(
                "Cron",
                placeholder="0 9 * * 1-5  (工作日 9:00)",
                key="sched_cron_input",
            )

            # Preview
            if cron_expr.strip():
                from src.engines.cron_scheduler import parse_cron
                valid = parse_cron(cron_expr.strip())
                if valid:
                    st.success(f"✅ `{cron_expr}` — 当前时间匹配！")
                else:
                    st.info(f"ℹ️ `{cron_expr}` — 当前时间不匹配，将在下个匹配时刻执行。")
                st.caption(_describe_cron(cron_expr.strip()))

            submitted = st.form_submit_button("💾 保存定时", type="primary", use_container_width=True)

            if submitted:
                if not selected_label:
                    st.error("请选择一个计划")
                elif not cron_expr.strip():
                    st.error("请输入 Cron 表达式")
                else:
                    plan = plan_options[selected_label]
                    try:
                        store.update(plan["plan_id"], cron_expression=cron_expr.strip())
                        st.success(f"定时已添加: {plan['plan_name']} → `{cron_expr}`")
                        st.caption("切换到「定时计划列表」查看")
                    except Exception as e:
                        st.error(f"保存失败: {e}")

        # ── Cron Presets (outside form) ─────────────
        st.caption("快捷预设 (点击填入上方 Cron 输入框):")
        preset_cols = st.columns(4)
        presets = {
            "工作日 9:00": "0 9 * * 1-5",
            "每天 9:00": "0 9 * * *",
            "每小时": "0 * * * *",
            "每天午夜": "0 0 * * *",
        }
        for (label, expr), col in zip(presets.items(), preset_cols):
            with col:
                if st.button(label, key=f"preset_{label}", use_container_width=True):
                    st.session_state["sched_cron_input"] = expr
                    st.rerun()

    finally:
        store.close_connection()


# ── Helpers ──────────────────────────────────────────────────

def _describe_cron(cron_expr: str) -> str:
    """Return a human-readable description of a cron expression."""
    try:
        parts = cron_expr.strip().split()
        if len(parts) != 5:
            return "格式: 分 时 日 月 周"

        minute, hour, dom, month, dow = parts

        desc_parts = []

        # Minute
        if minute == "*":
            desc_parts.append("每分钟")
        elif minute.startswith("*/"):
            desc_parts.append(f"每 {minute[2:]} 分钟")
        else:
            desc_parts.append(f"第 {minute} 分")

        # Hour
        if hour == "*":
            desc_parts.append("每小时")
        elif hour.startswith("*/"):
            desc_parts.append(f"每 {hour[2:]} 小时")
        else:
            desc_parts.append(f"{hour} 时")

        # Day of week
        dow_names = {"0": "周日", "1": "周一", "2": "周二", "3": "周三",
                     "4": "周四", "5": "周五", "6": "周六"}
        if dow == "*":
            if dom == "*":
                desc_parts.append("每天")
            else:
                desc_parts.append(f"每月 {dom} 号")
        elif "-" in dow:
            lo, hi = dow.split("-")
            desc_parts.append(f"{dow_names.get(lo, lo)}-{dow_names.get(hi, hi)}")
        else:
            dow_list = [dow_names.get(d.strip(), d.strip()) for d in dow.split(",")]
            desc_parts.append("、".join(dow_list))

        return " ".join(desc_parts)
    except Exception:
        return cron_expr
