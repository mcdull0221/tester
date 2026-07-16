"""Test Cases page — CRUD table, import/export, filtering, batch operations."""

import json
import os
import tempfile
from datetime import datetime, timezone
from typing import Any

import pandas as pd
import streamlit as st

from src.ui.components import section_header, status_badge


# ── Helpers ────────────────────────────────────────────────────

def _attr(obj: Any, name: str, default: Any = "") -> Any:
    """Safe attribute access for both dataclass objects and dicts."""
    if hasattr(obj, name):
        return getattr(obj, name, default)
    if isinstance(obj, dict):
        return obj.get(name, default)
    return default


# ── Steps Editor ────────────────────────────────────────────────

def _render_steps_editor(key_prefix: str) -> list[dict]:
    """Reusable step editor. Returns list of {step, action, data, expected}."""
    step_key = f"{key_prefix}_steps"
    if step_key not in st.session_state:
        st.session_state[step_key] = []

    steps = st.session_state[step_key]
    st.caption(f"测试步骤 ({len(steps)} 步)")

    del_indices = []

    # ── Step reordering: select step + up/down buttons ──
    if len(steps) >= 2:
        sel_key = f"{step_key}_sel"
        sel_idx = st.selectbox(
            "选择要调整顺序的步骤",
            options=list(range(len(steps))),
            format_func=lambda x: f"步骤 {x+1}: {steps[x].get('action', '(空)')[:30]}",
            key=sel_key,
        )
        c_up, c_dn, c_add, _ = st.columns([1, 1, 1, 3])
        with c_up:
            if st.button("↑ 上移", key=f"{step_key}_upbtn", width='stretch'):
                if sel_idx > 0:
                    steps.insert(sel_idx - 1, steps.pop(sel_idx))
                    st.rerun()
        with c_dn:
            if st.button("↓ 下移", key=f"{step_key}_dnbtn", width='stretch'):
                if sel_idx < len(steps) - 1:
                    steps.insert(sel_idx + 1, steps.pop(sel_idx))
                    st.rerun()
        with c_add:
            pass  # placeholder
    else:
        c_add, _ = st.columns([1, 5])
        with c_add:
            pass

    # ── Step rows: action / data / expected / delete ──
    for i, s in enumerate(steps):
        c_num, c_act, c_data, c_exp, c_del = st.columns([0.4, 2.5, 2, 2.5, 0.5])
        with c_num:
            st.caption(f"#{i + 1}")
        with c_act:
            s["action"] = st.text_input(
                "操作", value=s.get("action", ""),
                key=f"{step_key}_action_{i}",
                label_visibility="collapsed",
                placeholder="如: 点击登录按钮",
            )
        with c_data:
            s["data"] = st.text_input(
                "数据", value=s.get("data", ""),
                key=f"{step_key}_data_{i}",
                label_visibility="collapsed",
                placeholder="如: admin / 123456",
            )
        with c_exp:
            s["expected"] = st.text_input(
                "预期", value=s.get("expected", ""),
                key=f"{step_key}_exp_{i}",
                label_visibility="collapsed",
                placeholder="如: 跳转到首页",
            )
        with c_del:
            if st.button("✕", key=f"{step_key}_del_{i}", help="删除"):
                del_indices.append(i)

    if del_indices:
        for idx in reversed(del_indices):
            steps.pop(idx)
        st.rerun()

    c1, c2 = st.columns([1, 5])
    with c1:
        if st.button("+ 添加步骤", key=f"{step_key}_add", width='stretch'):
            steps.append({
                "step": len(steps) + 1,
                "action": "", "data": "", "expected": "",
            })
            st.rerun()

    return [dict(s, step=i + 1) for i, s in enumerate(st.session_state[step_key])]


def _steps_to_test_steps(steps: list[dict]) -> list:
    """Convert step dicts to TestStep objects."""
    from src.storage.case_model import TestStep
    return [
        TestStep(
            step=s.get("step", i + 1),
            action=s.get("action", ""),
            data=s.get("data", ""),
            expected=s.get("expected", ""),
        )
        for i, s in enumerate(steps)
    ]


def _test_steps_to_dicts(steps) -> list[dict]:
    """Convert TestStep objects or JSON to list of dicts."""
    if isinstance(steps, str):
        try:
            steps = json.loads(steps)
        except (json.JSONDecodeError, TypeError):
            return []
    if not steps:
        return []
    result = []
    for i, s in enumerate(steps):
        if hasattr(s, "step"):
            result.append({
                "step": s.step,
                "action": getattr(s, "action", ""),
                "data": getattr(s, "data", ""),
                "expected": getattr(s, "expected", ""),
            })
        elif isinstance(s, dict):
            result.append({
                "step": s.get("step", i + 1),
                "action": s.get("action", ""),
                "data": s.get("data", ""),
                "expected": s.get("expected", ""),
            })
    return result


# ── R2: Create Case ────────────────────────────────────────────

def _render_create_case_form(store) -> None:
    """Render the new case creation form."""
    st.subheader("新建测试用例")

    # Steps editor OUTSIDE the form (has its own buttons)
    _render_steps_editor("create")

    with st.form("create_case_form"):
        test_item = st.text_input("测试标题 *", placeholder="如: 登录成功验证")
        module_path = st.text_input(
            "所属模块 *",
            placeholder="如: 智能体自动化测试平台/登录模块/密码登录",
            help="以 '/' 分割层级，如: 项目名/模块一/模块二",
        )

        col1, col2 = st.columns(2)
        with col1:
            priority = st.selectbox("优先级", ["P0", "P1", "P2", "P3"], index=2)
        with col2:
            case_type = st.selectbox(
                "测试类型", ["功能测试", "性能测试", "安全测试", "兼容性测试", "接口测试"]
            )

        preconditions = st.text_area("前置条件", height=68, placeholder="如: 用户已注册且未登录")

        st.caption(
            "💡 建议格式（每行一条）：\n"
            "1. 已登录系统\n"
            "2. 已进入[页面名称]页面\n"
            "3. [数据/状态]不为空/已配置"
        )

        st.info(
            "📋 **用例隔离设计建议**：\n"
            "- 用例之间应相互独立，不依赖其他用例的执行结果\n"
            "- 如果用例会修改数据（创建/删除），应在备注中说明\n"
            "- 前置条件应包含页面入口信息，执行引擎会自动导航"
        )

        target_url = st.text_input(
            "目标地址",
            placeholder="留空则从前置条件自动推断或使用全局默认地址",
            help="测试目标 URL。填写后优先生效，否则引擎会从前置条件中自动推断",
        )

        # Expected result AFTER steps (user request)
        expected_result = st.text_area("预期结果", height=68, placeholder="如: 登录成功，跳转到首页")

        remark = st.text_area("备注", height=50, placeholder="可选备注")

        col3, col4 = st.columns(2)
        with col3:
            tags = st.text_input("标签", placeholder="逗号分隔，如: 冒烟, 回归")
        with col4:
            sub_function = st.text_input("子功能", placeholder="可选")

        submitted = st.form_submit_button("💾 保存用例", type="primary", width="stretch")

        if submitted:
            if not test_item.strip():
                st.error("请输入测试标题")
                return
            if not module_path.strip():
                st.error("请输入所属模块")
                return

            from src.storage.case_model import TestCase

            steps_data = st.session_state.get("create_steps", [])
            test_steps = _steps_to_test_steps(steps_data)

            case = TestCase(
                case_id="",
                test_item=test_item.strip(),
                module_path=module_path.strip(),
                sub_function=sub_function.strip(),
                priority=priority,
                case_type=case_type,
                preconditions=preconditions,
                expected_result=expected_result,
                test_steps=test_steps,
                tags=tags.strip(),
                remark=remark.strip(),
                status="启用",
                review_status="待评审",
                source_type="手工录入",
                target_url=target_url.strip(),
            )

            try:
                case_id = store.insert(case)
                st.success(f"用例已创建: {case_id}")
                st.session_state.pop("create_steps", None)
                st.session_state["show_create_form"] = False
                st.rerun()
            except Exception as e:
                st.error(f"创建失败: {e}")


# ── R1: Edit Case ──────────────────────────────────────────────

def _render_case_edit_form(case, store) -> None:
    """Render edit form pre-populated from existing case."""
    cid = _attr(case, "case_id", "")

    st.subheader(f"编辑用例: {cid}")

    # Steps editor OUTSIDE the form (has its own buttons)
    _render_steps_editor(f"edit_{cid}")

    with st.form(f"edit_case_form_{cid}"):
        test_item = st.text_input("测试标题 *", value=_attr(case, "test_item", ""))
        module_path = st.text_input(
            "所属模块 *",
            value=_attr(case, "module_path", ""),
            help="以 '/' 分割层级，如: 项目名/模块一/模块二",
        )

        col1, col2, col3 = st.columns(3)
        with col1:
            priorities = ["P0", "P1", "P2", "P3"]
            cur_p = _attr(case, "priority", "P2")
            p_idx = priorities.index(cur_p) if cur_p in priorities else 2
            priority = st.selectbox("优先级", priorities, index=p_idx)
        with col2:
            types = ["功能测试", "性能测试", "安全测试", "兼容性测试", "接口测试"]
            cur_t = _attr(case, "case_type", "功能测试")
            t_idx = types.index(cur_t) if cur_t in types else 0
            case_type = st.selectbox("测试类型", types, index=t_idx)
        with col3:
            statuses = ["启用", "禁用", "废弃"]
            cur_s = _attr(case, "status", "启用")
            s_idx = statuses.index(cur_s) if cur_s in statuses else 0
            status = st.selectbox("状态", statuses, index=s_idx)

        col4, col5 = st.columns(2)
        with col4:
            reviews = ["待评审", "评审通过", "需修改", "评审不通过"]
            cur_r = _attr(case, "review_status", "待评审")
            r_idx = reviews.index(cur_r) if cur_r in reviews else 0
            review_status = st.selectbox("评审状态", reviews, index=r_idx)
        with col5:
            sub_function = st.text_input("子功能", value=_attr(case, "sub_function", ""))

        preconditions = st.text_area("前置条件", value=_attr(case, "preconditions", ""), height=68)

        st.caption(
            "💡 建议格式（每行一条）：\n"
            "1. 已登录系统\n"
            "2. 已进入[页面名称]页面\n"
            "3. [数据/状态]不为空/已配置"
        )

        target_url = st.text_input(
            "目标地址",
            value=_attr(case, "target_url", ""),
            placeholder="留空则从前置条件自动推断或使用全局默认地址",
            help="测试目标 URL。填写后优先生效",
        )

        # Expected result placed AFTER steps (user request)
        expected_result = st.text_area("预期结果", value=_attr(case, "expected_result", ""), height=68)

        remark = st.text_area("备注", value=_attr(case, "remark", ""), height=50)

        col6, col7 = st.columns(2)
        with col6:
            tags = st.text_input("标签", value=_attr(case, "tags", ""))
        with col7:
            version = st.text_input("版本", value=_attr(case, "version", "v1.0"))

        # Cancel / Save
        cc1, cc2 = st.columns([1, 3])
        with cc1:
            cancel = st.form_submit_button("取消", width="stretch")
        with cc2:
            submitted = st.form_submit_button("💾 保存修改", type="primary", width="stretch")

        if cancel:
            st.session_state.pop("editing_case_id", None)
            st.session_state.pop(f"edit_{cid}_steps", None)
            st.rerun()

        if submitted:
            if not test_item.strip():
                st.error("请输入测试标题")
                return
            if not module_path.strip():
                st.error("请输入所属模块")
                return

            from src.storage.case_model import TestCase

            steps_data = st.session_state.get(f"edit_{cid}_steps", [])
            test_steps = _steps_to_test_steps(steps_data)

            updated = TestCase(
                case_id=cid,
                test_item=test_item.strip(),
                module_path=module_path.strip(),
                sub_function=sub_function.strip(),
                priority=priority,
                case_type=case_type,
                status=status,
                review_status=review_status,
                preconditions=preconditions,
                expected_result=expected_result,
                test_steps=test_steps,
                tags=tags.strip(),
                remark=remark.strip(),
                version=version.strip(),
                source_type=_attr(case, "source_type", "手工录入"),
                created_at=_attr(case, "created_at", ""),
                created_by=_attr(case, "created_by", ""),
                exec_count=_attr(case, "exec_count", 0),
                pass_count=_attr(case, "pass_count", 0),
                fail_count=_attr(case, "fail_count", 0),
                last_exec_at=_attr(case, "last_exec_at", ""),
                last_exec_env=_attr(case, "last_exec_env", ""),
                actual_result=_attr(case, "actual_result", ""),
                target_url=target_url.strip(),
            )

            try:
                ok = store.update(updated)
                if ok:
                    st.success(f"用例 {cid} 已更新")
                    st.session_state.pop("editing_case_id", None)
                    st.session_state.pop(f"edit_{cid}_steps", None)
                    st.rerun()
                else:
                    st.error(f"用例 {cid} 不存在")
            except Exception as e:
                st.error(f"更新失败: {e}")


def _render_case_detail_with_edit_button(case) -> None:
    """Read-only detail with an Edit button."""
    from src.ui.util import render_case_detail

    render_case_detail(case, expanded=True)

    cid = _attr(case, "case_id", "")
    col_a, col_b = st.columns([1, 5])
    with col_a:
        if st.button("✏️ 编辑用例", key=f"edit_btn_{cid}", type="secondary", width="stretch"):
            # Pre-seed steps into session state
            steps = _attr(case, "test_steps", None)
            step_dicts = _test_steps_to_dicts(steps) if steps is not None else []
            st.session_state[f"edit_{cid}_steps"] = step_dicts
            st.session_state["editing_case_id"] = cid
            st.rerun()


# ── R3: Batch Operations ───────────────────────────────────────

def _render_batch_checkbox_table(cases: list) -> list[str]:
    """Render table with checkbox column. Returns list of checked case_ids."""
    if not cases:
        return []

    df_data = []
    for c in cases:
        cid = _attr(c, "case_id", "")
        df_data.append({
            "选择": False,
            "用例编号": cid,
            "测试标题": _attr(c, "test_item", "")[:50],
            "优先级": _attr(c, "priority", ""),
            "平台": _attr(c, "exec_mode", "dom"),
            "状态": _attr(c, "status", ""),
            "来源": _attr(c, "source_type", ""),
            "所属模块": _attr(c, "module_path", "")[:35],
        })

    df = pd.DataFrame(df_data)

    edited_df = st.data_editor(
        df,
        width="stretch",
        hide_index=True,
        column_config={
            "选择": st.column_config.CheckboxColumn("选择", width="small"),
            "用例编号": st.column_config.TextColumn(width="small"),
            "测试标题": st.column_config.TextColumn(width="large"),
            "优先级": st.column_config.TextColumn(width="small"),
            "平台": st.column_config.TextColumn(width="small"),
            "状态": st.column_config.TextColumn(width="small"),
            "来源": st.column_config.TextColumn(width="small"),
            "所属模块": st.column_config.TextColumn(width="medium"),
        },
        disabled=["用例编号", "测试标题", "优先级", "平台", "状态", "来源", "所属模块"],
        key="cases_data_editor",
        num_rows="fixed",
    )

    selected = edited_df[edited_df["选择"] == True]  # noqa: E712
    return selected["用例编号"].tolist() if not selected.empty else []


def _render_batch_action_bar(store, selected_ids: list[str], db_path: str) -> None:
    """Show batch action bar when cases are selected."""
    if not selected_ids:
        return

    st.info(f"已选择 {len(selected_ids)} 条用例")

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button("✅ 启用", key="batch_enable", width="stretch"):
            count = store.batch_update_status(selected_ids, "启用")
            st.success(f"已启用 {count} 条")
            st.rerun()
    with c2:
        if st.button("🚫 禁用", key="batch_disable", width="stretch"):
            count = store.batch_update_status(selected_ids, "禁用")
            st.success(f"已禁用 {count} 条")
            st.rerun()
    with c3:
        if st.button("🗑 废弃", key="batch_deprecate", width="stretch"):
            count = store.batch_update_status(selected_ids, "废弃")
            st.success(f"已废弃 {count} 条")
            st.rerun()
    with c4:
        if st.button("📋 加入测试计划", key="batch_to_plan", width="stretch"):
            st.session_state["batch_case_ids"] = selected_ids
            st.session_state["show_batch_plan_form"] = True
            st.rerun()

    # Show plan form if triggered
    if st.session_state.get("show_batch_plan_form"):
        _render_batch_plan_form(db_path, st.session_state.get("batch_case_ids", []), store)


# ── Batch Plan Form ────────────────────────────────────────────

def _render_batch_plan_form(db_path: str, case_ids: list, case_store):
    """Render form to add selected cases to a plan."""
    from src.storage.plan_store import PlanStore

    st.info(f"将 {len(case_ids)} 条已选用例添加到计划")

    col1, col2 = st.columns(2)
    with col1:
        plan_mode = st.radio("选择方式", ["新建计划", "已有计划"], horizontal=True, key="batch_plan_mode")
    with col2:
        if st.button("❌ 取消", key="cancel_batch_plan", width="stretch"):
            st.session_state["show_batch_plan_form"] = False
            st.session_state["batch_case_ids"] = []
            st.rerun()

    plan_store = PlanStore(db_path)
    try:
        if plan_mode == "新建计划":
            with st.form("batch_new_plan_form"):
                plan_name = st.text_input("计划名称 *", placeholder="如: 批量回归测试")
                plan_type = st.selectbox("计划类型", ["冒烟测试", "回归测试", "全量测试", "自定义"])
                remark = st.text_area("备注 (可选)")

                if st.form_submit_button("💾 创建并添加", type="primary", width="stretch"):
                    if not plan_name:
                        st.error("请输入计划名称")
                    else:
                        try:
                            plan_id = plan_store.insert(
                                plan_name=plan_name,
                                plan_type=plan_type,
                                case_ids=case_ids,
                                created_by="WebUI-Batch",
                            )
                            st.success(f"计划已创建: {plan_id} ({len(case_ids)} 条用例)")
                            st.session_state["show_batch_plan_form"] = False
                            st.session_state["batch_case_ids"] = []
                            st.rerun()
                        except Exception as e:
                            st.error(f"创建失败: {e}")
        else:
            existing_plans = plan_store.list_all(limit=50)
            plan_options = {
                f"{p.get('plan_name', '')} ({p.get('plan_id', '')})": p
                for p in existing_plans
            }
            if not plan_options:
                st.info("暂无已有计划，请选择「新建计划」")
            else:
                selected_label = st.selectbox("选择计划", list(plan_options.keys()), key="batch_existing_plan")
                if st.button("➕ 添加到此计划", type="primary", key="batch_add_existing", width="stretch"):
                    plan = plan_options[selected_label]
                    try:
                        plan_store.add_cases(plan["plan_id"], case_ids)
                        st.success(f"已添加 {len(case_ids)} 条用例到计划 '{plan.get('plan_name')}'")
                        st.session_state["show_batch_plan_form"] = False
                        st.session_state["batch_case_ids"] = []
                        st.rerun()
                    except Exception as e:
                        st.error(f"添加失败: {e}")
    finally:
        plan_store.close_connection()


# ── Import / Export ────────────────────────────────────────────

def _render_import_tab(db_path: str, default_module: str) -> None:
    """Render the import tab with file upload and options."""
    imp_type = st.selectbox("文件格式", ["Excel (.xlsx)", "XMind (.xmind)"], key="imp_type")
    uploaded = st.file_uploader(
        "上传文件",
        type=["xlsx", "xmind"],
        key="imp_file",
        help="支持 .xlsx (Excel) 和 .xmind (XMind) 格式",
    )

    col1, col2 = st.columns(2)
    with col1:
        module = st.text_input("目标模块", value=default_module, key="imp_module",
                               placeholder="如: 登录模块")
    with col2:
        if imp_type.startswith("Excel"):
            sheet = st.text_input("Sheet 名称 (可选)", key="imp_sheet",
                                  placeholder="默认第一个 Sheet")

    if not uploaded:
        st.info("请先上传用例文件 (.xlsx 或 .xmind)")
        return

    st.caption(f"已选择: {uploaded.name} ({uploaded.size / 1024:.1f} KB)")

    if st.button("🚀 开始导入", type="primary", key="imp_btn"):
        suffix = ".xlsx" if imp_type.startswith("Excel") else ".xmind"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            tmp.write(uploaded.read())
            tmp_path = tmp.name

        try:
            if imp_type.startswith("Excel"):
                from scripts.import_excel_cases import import_excel
                count = import_excel(
                    tmp_path,
                    sheet_name=sheet or None,
                    module_path=module,
                    db_path=db_path,
                )
            else:
                from scripts.import_xmind_cases import import_xmind
                count = import_xmind(
                    tmp_path,
                    module_path=module,
                    db_path=db_path,
                )

            if count > 0:
                st.success(f"成功导入 {count} 条用例！刷新页面即可查看。")
                if st.button("🔄 刷新列表"):
                    st.rerun()
            else:
                st.warning("未导入任何用例。请检查文件格式和内容。")
        except Exception as e:
            st.error(f"导入失败: {e}")
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def _render_export_tab(store, db_path: str) -> None:
    """Render the export tab with Excel and XMind download options."""
    st.caption("将当前筛选结果导出为文件。")

    total_cases = store.count()
    st.metric("可导出的用例总数", total_cases)

    export_format = st.selectbox(
        "导出格式",
        ["Excel (.xlsx) — 10列模板格式", "XMind (.xmind) — 思维导图格式"],
        key="export_format",
    )

    if export_format.startswith("Excel"):
        if st.button("📥 导出全部用例为 Excel", type="primary", key="export_excel_btn"):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
                export_path = tmp.name

            try:
                count = store.export_to_excel(export_path, template=True)
                with open(export_path, "rb") as f:
                    data = f.read()

                st.download_button(
                    label="📥 下载 Excel 文件",
                    data=data,
                    file_name="test_cases_export.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="download_excel_export",
                )
                st.success(f"已导出 {count} 条用例")
            except Exception as e:
                st.error(f"导出失败: {e}")
            finally:
                try:
                    os.unlink(export_path)
                except OSError:
                    pass
    else:
        if st.button("📥 导出全部用例为 XMind", type="primary", key="export_xmind_btn"):
            with tempfile.NamedTemporaryFile(delete=False, suffix=".xmind") as tmp:
                export_path = tmp.name

            try:
                from scripts.export_xmind_cases import export_xmind
                count = export_xmind(export_path, db_path=db_path)
                with open(export_path, "rb") as f:
                    data = f.read()

                st.download_button(
                    label="📥 下载 XMind 文件",
                    data=data,
                    file_name="test_cases_export.xmind",
                    mime="application/octet-stream",
                    key="download_xmind_export",
                )
                st.success(f"已导出 {count} 条用例到 XMind")
            except Exception as e:
                st.error(f"导出失败: {e}")
            finally:
                try:
                    os.unlink(export_path)
                except OSError:
                    pass


# ── Main Page ──────────────────────────────────────────────────

def show():
    st.title("📋 测试用例")

    from src.utils.config import load_config
    from src.cli.util import resolve_db_path
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    # 用例类型 Tab
    _render_functional_cases(db_path)


def _render_functional_cases(db_path: str):
    """渲染功能测试用例页面（原有逻辑）。"""
    from src.storage.case_store import CaseStore
    store = CaseStore(db_path)

    # 同步探索生成的用例
    try:
        added = store.sync_exploration_cases()
        if added > 0:
            st.toast(f"已同步 {added} 条探索用例", icon="🔄")
    except Exception:
        pass

    try:
        # ── R2: Create Case button ──────────
        col_title, col_create = st.columns([3, 1])
        with col_create:
            if st.button("➕ 新建用例", type="primary", width="stretch"):
                st.session_state["show_create_form"] = True

        if st.session_state.get("show_create_form"):
            _render_create_case_form(store)
            st.divider()

        # ── Filters ─────────────────────────
        col1, col2, col3, col4, col5 = st.columns(5)
        with col1:
            status_filter = st.selectbox(
                "状态", ["全部", "启用", "禁用", "废弃"], key="case_status"
            )
        with col2:
            platform_filter = st.selectbox(
                "平台", ["全部", "dom", "visual", "api"],
                format_func=lambda x: {
                    "全部": "全部", "dom": "DOM", "visual": "Visual", "api": "API"
                }[x],
                key="case_platform",
            )
        with col3:
            source_filter = st.selectbox(
                "来源", ["全部", "手工录入", "AI生成", "XMind导入", "Excel导入"],
                key="case_source",
            )
        with col4:
            review_filter = st.selectbox(
                "评审", ["全部", "待评审", "评审通过", "需修改", "评审不通过"], key="case_review"
            )
        with col5:
            search_text = st.text_input(
                "🔍 搜索",
                placeholder="编号/测试项/模块...",
                key="case_search",
                help="模糊匹配用例编号、测试项和模块路径",
            )

        # ── R4: Hierarchical module filter ──
        from src.ui.util import render_module_filter
        selected_module = render_module_filter(store, "case", label="模块筛选")

        # ── Load Cases ──────────────────────
        kwargs = {"limit": 500}
        if status_filter != "全部":
            kwargs["status"] = status_filter
        if selected_module:
            kwargs["module_path"] = selected_module
        cases = store.list_all(**kwargs)

        # Python-side filtering for review, platform, source, and search
        if review_filter != "全部":
            cases = [c for c in cases if _attr(c, "review_status", "") == review_filter]
        if platform_filter != "全部":
            cases = [c for c in cases if _attr(c, "exec_mode", "dom") == platform_filter]
        if source_filter != "全部":
            cases = [c for c in cases if _attr(c, "source_type", "") == source_filter]
        if search_text:
            q = search_text.lower()
            cases = [c for c in cases if (
                q in (_attr(c, "case_id", "") or "").lower()
                or q in (_attr(c, "test_item", "") or "").lower()
                or q in (_attr(c, "module_path", "") or "").lower()
            )]

        section_header(f"共 {len(cases)} 条用例")

        if not cases:
            st.info("没有匹配的用例")
        else:
            # ── R3: Batch checkbox table ─────
            selected_ids = _render_batch_checkbox_table(cases)
            _render_batch_action_bar(store, selected_ids, db_path)

            # ── Case Detail / Edit ───────────
            case_id_options = [_attr(c, "case_id", "") for c in cases]
            selected_case_id = st.selectbox(
                "查看详情 (选择用例编号)", [""] + case_id_options,
                key="case_detail_select",
            )
            if selected_case_id:
                editing_id = st.session_state.get("editing_case_id")
                if editing_id == selected_case_id:
                    case = store.get(selected_case_id)
                    if case:
                        _render_case_edit_form(case, store)
                else:
                    case = store.get(selected_case_id)
                    if case:
                        _render_case_detail_with_edit_button(case)

        # ── Import / Export ──────────────────
        st.divider()
        section_header("导入 / 导出")

        tab_import, tab_export = st.tabs(["📤 导入用例", "📥 导出用例"])

        with tab_import:
            _render_import_tab(db_path, selected_module or "")

        with tab_export:
            _render_export_tab(store, db_path)

    finally:
        store.close()


# ── API 接口用例 Tab ────────────────────────────────────────────

def _render_api_cases(db_path: str):
    """渲染 API 接口用例页面。"""
    from src.storage.api_case_store import ApiCaseStore

    api_store = ApiCaseStore(db_path)

    st.subheader("🔌 API 接口用例")

    # 统计
    total = api_store.count()
    st.metric("接口用例总数", total)

    # 筛选
    col1, col2, col3 = st.columns(3)
    with col1:
        search_text = st.text_input("🔍 搜索", placeholder="URL / 模块 / 用例编号...", key="api_search")
    with col2:
        method_filter = st.selectbox("请求方式", ["全部", "GET", "POST", "PUT", "DELETE", "PATCH"], key="api_method_filter")
    with col3:
        st.write("")  # placeholder

    # 加载
    cases = api_store.list_all(limit=500)

    # 过滤
    if method_filter != "全部":
        cases = [c for c in cases if c.method == method_filter]
    if search_text:
        q = search_text.lower()
        cases = [c for c in cases if (
            q in c.api_url.lower()
            or q in c.module.lower()
            or q in c.case_no.lower()
            or q in c.expected_body.lower()
        )]

    section_header(f"共 {len(cases)} 条接口用例")

    if not cases:
        st.info("暂无接口用例，请通过「AI 生成」页面创建")
        return

    # 可编辑表格（支持行选择）
    import pandas as pd
    df_data = []
    for c in cases:
        df_data.append({
            "用例编号": c.case_no,
            "模块": c.module[:25],
            "接口URL": c.api_url[:50],
            "请求方式": c.method,
            "预期状态码": c.expected_status,
            "预期返回": c.expected_body[:60],
            "备注": c.remark[:40] if c.remark else "",
            "_id": c.id,
            "_index": len(df_data),
        })

    df = pd.DataFrame(df_data)

    # 使用 data_editor 支持行选择
    edited = st.data_editor(
        df.drop(columns=["_id", "_index"]),
        width="stretch",
        hide_index=True,
        num_rows="fixed",
        key="api_cases_editor",
        column_config={
            "用例编号": st.column_config.TextColumn(width="small"),
            "模块": st.column_config.TextColumn(width="medium"),
            "接口URL": st.column_config.TextColumn(width="large"),
            "请求方式": st.column_config.TextColumn(width="small"),
            "预期状态码": st.column_config.NumberColumn(width="small"),
            "预期返回": st.column_config.TextColumn(width="medium"),
            "备注": st.column_config.TextColumn(width="medium"),
        },
        disabled=True,
    )

    # 用行选择实现详情查看
    selected_rows = edited.index.to_list() if hasattr(edited, 'index') else []
    # 通过 session_state 跟踪选中行
    sel_key = "api_cases_selected_index"
    if sel_key not in st.session_state:
        st.session_state[sel_key] = -1

    # 行选择下拉（用 case_no 做 key 直接映射）
    all_options = [""] + [f"[{c.method}] {c.case_no} — {c.api_url}" for c in cases]
    case_by_label = {f"[{c.method}] {c.case_no} — {c.api_url}": c for c in cases}

    selected_label = st.selectbox(
        "选择用例查看/编辑详情",
        all_options,
        key="api_case_detail_select",
    )

    if selected_label and selected_label in case_by_label:
        _render_api_case_detail(api_store, case_by_label[selected_label])

    # 批量操作
    col_del, col_export = st.columns(2)
    with col_del:
        if st.button("🗑 清空全部接口用例", key="api_clear_all", type="secondary"):
            deleted = api_store.delete_by_project("")
            st.warning(f"已删除 {deleted} 条接口用例")
            st.rerun()
    with col_export:
        if st.button("📥 导出为 Excel", key="api_export_excel"):
            from tempfile import NamedTemporaryFile
            with NamedTemporaryFile(delete=False, suffix=".xlsx") as tmp:
                export_path = tmp.name
            try:
                api_store.export_to_excel(export_path)
                with open(export_path, "rb") as f:
                    data = f.read()
                st.download_button(
                    label="📥 下载接口用例 Excel",
                    data=data,
                    file_name="api_test_cases.xlsx",
                    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    key="download_api_excel",
                )
            except Exception as e:
                st.error(f"导出失败: {e}")
            finally:
                try:
                    os.unlink(export_path)
                except OSError:
                    pass


def _render_api_case_detail(api_store, case):
    """渲染 API 用例详情 + 编辑表单。"""
    from src.storage.api_case_model import ApiCase

    st.divider()
    st.subheader(f"📝 {case.case_no}")

    edit_mode = st.session_state.get("api_case_edit_mode") == case.id

    if not edit_mode:
        # 只读详情
        col_a, col_b = st.columns(2)
        with col_a:
            st.write(f"**用例编号**: {case.case_no}")
            st.write(f"**模块**: {case.module}")
            st.write(f"**请求方式**: {case.method}")
            st.write(f"**接口URL**: `{case.api_url}`")
            st.write(f"**完整URL**: `{case.full_url}`")
        with col_b:
            st.write(f"**预期状态码**: {case.expected_status}")
            st.write(f"**预期返回**: {case.expected_body}")
            if case.extract_params:
                st.write(f"**提取参数**: {case.extract_params}")
            if case.required_params:
                st.write(f"**需要参数**: {case.required_params}")

        if case.json_params and case.json_params != "{}":
            with st.expander("JSON 参数"):
                st.code(case.json_params, language="json")
        if case.url_params and case.url_params != "{}":
            with st.expander("URL 参数"):
                st.code(case.url_params, language="json")
        if case.remark:
            st.write(f"**备注**: {case.remark}")

        col_edit, col_del = st.columns(2)
        with col_edit:
            if st.button("✏️ 编辑", key=f"api_edit_{case.id}"):
                st.session_state["api_case_edit_mode"] = case.id
                st.rerun()
        with col_del:
            if st.button("🗑 删除", key=f"api_del_{case.id}", type="secondary"):
                api_store.delete(case.id)
                st.success(f"已删除 {case.case_no}")
                st.rerun()
    else:
        # 编辑表单
        with st.form(f"api_edit_form_{case.id}"):
            st.caption("编辑接口用例")

            col1, col2 = st.columns(2)
            with col1:
                new_module = st.text_input("模块", value=case.module)
                new_method = st.selectbox("请求方式", ["GET", "POST", "PUT", "DELETE", "PATCH"],
                                          index=["GET", "POST", "PUT", "DELETE", "PATCH"].index(case.method) if case.method in ["GET", "POST", "PUT", "DELETE", "PATCH"] else 0)
            with col2:
                new_api_url = st.text_input("接口URL", value=case.api_url)
                new_expected_status = st.number_input("预期状态码", value=case.expected_status, min_value=100, max_value=599)

            new_expected_body = st.text_input("预期返回内容", value=case.expected_body)
            new_json_params = st.text_area("JSON 参数", value=case.json_params, height=80)
            new_url_params = st.text_area("URL 参数", value=case.url_params, height=60)
            new_extract_params = st.text_input("提取参数", value=case.extract_params)
            new_required_params = st.text_input("需要参数", value=case.required_params)
            new_remark = st.text_area("备注", value=case.remark, height=60)

            cc1, cc2 = st.columns(2)
            with cc1:
                cancel = st.form_submit_button("取消")
            with cc2:
                submit = st.form_submit_button("💾 保存修改", type="primary")

            if cancel:
                st.session_state["api_case_edit_mode"] = None
                st.rerun()

            if submit:
                case.module = new_module
                case.method = new_method
                case.api_url = new_api_url
                case.expected_status = int(new_expected_status)
                case.expected_body = new_expected_body
                case.json_params = new_json_params
                case.url_params = new_url_params
                case.extract_params = new_extract_params
                case.required_params = new_required_params
                case.remark = new_remark
                api_store.update(case)
                st.session_state["api_case_edit_mode"] = None
                st.success(f"已更新 {case.case_no}")
                st.rerun()
