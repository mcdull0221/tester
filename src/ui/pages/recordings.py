"""录制审核页面 — 审核功能测试录制到的 API 请求，转为接口测试用例。"""
import json
import streamlit as st

from src.storage.execution_store import ExecutionStore
from src.storage.case_store import CaseStore
from src.storage.api_step_store import ApiStepStore
from src.drivers.network_recorder import filter_api_calls


def show():
    st.title("📡 录制审核")
    st.caption("审核功能测试执行中录制到的 API 请求，确认后转为接口测试用例")

    exec_store = ExecutionStore()

    # ── Step 1: 选择执行记录 ──
    st.subheader("1. 选择执行记录")
    records = exec_store.list_recent(limit=50, days=7)

    # 过滤有录制数据的记录
    recorded = []
    for r in records:
        try:
            data = json.loads(r.get("step_results", "[]")) if isinstance(r.get("step_results"), str) else r.get("step_results", [])
        except (json.JSONDecodeError, TypeError):
            data = []
        # 检查是否有 captured_api_calls（存储在 midscene_stats 或单独字段）
        stats = r.get("midscene_stats")
        if stats and isinstance(stats, str):
            try:
                stats = json.loads(stats)
            except (json.JSONDecodeError, TypeError):
                stats = None
        if stats and isinstance(stats, dict) and stats.get("captured_api_calls"):
            recorded.append((r, stats["captured_api_calls"]))

    if not recorded:
        st.info("暂无包含 API 录制数据的执行记录。请在执行页面开启「录制 API 请求」后重新执行功能测试。")
        st.markdown("**开启方式**：执行页面 → 勾选「📡 录制 API 请求」→ 执行功能用例")
        return

    # 选择执行记录
    options = [
        f"{r.get('exec_id', '?')} | {r.get('case_id', '?')} | {len(calls)} 条 API"
        for r, calls in recorded
    ]
    selected_idx = st.selectbox("选择执行记录", range(len(options)), format_func=lambda i: options[i])

    if selected_idx is None:
        return

    _, api_calls_raw = recorded[selected_idx]

    # ── Step 2: API 请求列表 ──
    st.subheader("2. 录制到的 API 请求")

    # 过滤选项
    col1, col2 = st.columns(2)
    with col1:
        include_pattern = st.text_input("URL 白名单 (正则)", value=r"/api/", key="rec_include")
    with col2:
        exclude_pattern = st.text_input("URL 黑名单 (正则)", value="", key="rec_exclude")

    include_pats = [include_pattern] if include_pattern else None
    exclude_pats = [exclude_pattern] if exclude_pattern else None
    filtered = filter_api_calls(
        [type("Obj", (), c)() for c in api_calls_raw],
        include_patterns=include_pats,
        exclude_patterns=exclude_pats,
    )
    # 转回 dict 展示
    filtered_dicts = [
        {
            "method": getattr(c, "method", ""),
            "url": getattr(c, "url", ""),
            "response_status": getattr(c, "response_status", 0),
            "duration_ms": getattr(c, "duration_ms", 0),
            "request_body": getattr(c, "request_body", "")[:200],
            "response_body": getattr(c, "response_body", "")[:200],
            "step_index": getattr(c, "step_index", -1),
        }
        for c in filtered
    ]

    if not filtered_dicts:
        st.warning("过滤后无匹配的 API 请求")
        return

    st.info(f"共 {len(filtered_dicts)} 条 API 请求")

    # 展示表格
    import pandas as pd
    df = pd.DataFrame(filtered_dicts)
    st.dataframe(
        df[["method", "url", "response_status", "duration_ms", "step_index"]],
        use_container_width=True,
        hide_index=True,
    )

    # ── Step 3: 选择要转换的请求 ──
    st.subheader("3. 选择要转为用例的请求")
    selected_apis = st.multiselect(
        "选择 API 请求",
        range(len(filtered_dicts)),
        default=list(range(len(filtered_dicts))),
        format_func=lambda i: f"[{filtered_dicts[i]['method']}] {filtered_dicts[i]['url']} → {filtered_dicts[i]['response_status']}",
        key="rec_select",
    )

    if not selected_apis:
        st.warning("请至少选择一条 API 请求")
        return

    # ── Step 4: 生成用例 ──
    st.subheader("4. 生成接口测试用例")

    col_a, col_b = st.columns(2)
    with col_a:
        module_name = st.text_input("模块名", value="录制生成", key="rec_module")
    with col_b:
        api_base_url = st.text_input("API 基地址", value="http://192.0.2.10:8080", key="rec_base_url")

    if st.button("🤖 AI 生成用例", type="primary", key="rec_gen"):
        selected_records = [filtered_dicts[i] for i in selected_apis]

        with st.spinner("AI 正在分析录制数据并生成用例..."):
            try:
                from src.agents.api_case_generator import ApiCaseGenerator
                case_store = CaseStore()
                api_step_store = ApiStepStore()
                gen = ApiCaseGenerator(case_store, api_step_store)

                cases = gen.from_recorded_apis(
                    module=module_name,
                    recorded_apis=selected_records,
                    api_base_url=api_base_url,
                )

                if cases:
                    # 展示生成的用例
                    st.success(f"生成了 {len(cases)} 条 API 用例")
                    for case in cases:
                        with st.expander(f"[{case.priority}] {case.test_item}"):
                            st.write(f"**子功能**: {case.sub_function}")
                            st.write(f"**场景类型**: {case.scenario_type}")
                            st.write(f"**预期结果**: {case.expected_result}")
                            for step in case.test_steps:
                                st.write(f"  步骤{step.step}: {step.action} ({step.action_type})")

                    # 保存按钮
                    if st.button("💾 确认保存", key="rec_save"):
                        case_store = CaseStore()
                        api_step_store = ApiStepStore()
                        gen = ApiCaseGenerator(case_store, api_step_store)
                        case_ids = gen.save_cases(cases)
                        st.success(f"已保存 {len(case_ids)} 条用例: {', '.join(case_ids)}")
                else:
                    st.warning("AI 未生成任何用例，请检查录制数据")

            except Exception as e:
                st.error(f"生成失败: {e}")
                st.exception(e)
