"""AI Explorer page — exploration, execution, and history.

Features:
- Explore pages and discover test points
- Execute test cases with POKB + VL hybrid mode
- View exploration history and statistics
"""
from __future__ import annotations
import streamlit as st
import json
import os
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def show():
    """Render the AI Explorer page."""
    st.title("🤖 AI 探索")
    st.caption("自主探索页面、发现测试点、混合执行测试用例")

    reports = _load_reports()

    tab_explore, tab_execute, tab_history, tab_stats = st.tabs([
        "🔍 探索新页面", "▶️ 混合执行", "📋 历史报告", "📊 统计概览"
    ])

    with tab_explore:
        _show_explore_tab()

    with tab_execute:
        _show_execute_tab()

    with tab_history:
        _show_history_tab(reports)

    with tab_stats:
        _show_stats_tab(reports)


def _show_explore_tab():
    """Show exploration configuration."""
    st.subheader("探索配置")

    with st.form("explore_form"):
        col1, col2 = st.columns(2)
        with col1:
            url = st.text_input(
                "目标 URL",
                value="https://app.example.com/#/device/list/iot",
                help="输入要探索的页面 URL"
            )
            module_name = st.text_input(
                "模块名称",
                value="设备中心",
                help="例如: 设备中心、订单中心"
            )
        with col2:
            max_depth = st.slider("探索深度", 1, 5, 1)
            runner_mode = st.selectbox(
                "执行模式",
                ["hybrid", "pokb", "vl"],
                index=0,
                help="hybrid: POKB+VL混合; pokb: 纯CSS; vl: 纯视觉"
            )

        submitted = st.form_submit_button("🔍 开始探索", type="primary")

    if submitted:
        with st.spinner("探索中... 预计需要 1-2 分钟"):
            result = _run_exploration(url=url, module_name=module_name, max_depth=max_depth)
            st.session_state["exploration_result"] = result

    if "exploration_result" in st.session_state:
        _display_results(st.session_state["exploration_result"])


def _show_execute_tab():
    """Show hybrid execution interface."""
    st.subheader("混合执行测试用例")
    st.caption("POKB 优先 → 文本定位 → VL 模型回退")

    # Load cases from database
    cases = _load_cases()

    if not cases:
        st.info("暂无测试用例。请先在探索页面生成用例，或手动导入。")
        return

    # Select cases to execute
    st.markdown("### 选择要执行的用例")

    case_options = [
        f"{c.case_id} | [{c.priority}] {c.test_item[:40]}"
        for c in cases
    ]

    selected_indices = st.multiselect(
        "选择用例",
        range(len(case_options)),
        format_func=lambda i: case_options[i],
        key="execute_cases"
    )

    if not selected_indices:
        st.info("请选择要执行的用例")
        return

    # Execution config
    col1, col2 = st.columns(2)
    with col1:
        target_url = st.text_input(
            "目标 URL",
            value="https://app.example.com/#/device/list/iot",
            help="测试执行的目标页面"
        )
    with col2:
        runner_mode = st.selectbox(
            "执行模式",
            ["hybrid", "pokb", "vl"],
            index=0,
            help="hybrid: 推荐; pokb: 快速; vl: 精准"
        )

    # Execute button
    if st.button("▶️ 开始执行", type="primary"):
        selected_cases = [cases[i] for i in selected_indices]
        _execute_cases(selected_cases, target_url, runner_mode)


def _execute_cases(cases, target_url, runner_mode):
    """Execute selected test cases with hybrid mode."""
    from src.storage.case_store import CaseStore
    from src.agents.executor_handler import ExecutorHandler
    from src.drivers.pokb import PageObjectKB
    from src.storage.execution_store import ExecutionStore
    from unittest.mock import MagicMock
    from playwright.sync_api import sync_playwright

    db_path = str(PROJECT_ROOT / "data" / "platform.db")

    # Initialize stores
    case_store = CaseStore(db_path=db_path)
    execution_store = ExecutionStore(db_path=db_path)
    pokb = PageObjectKB(db_path="data/pokb.db")

    executor = ExecutorHandler(
        agent=MagicMock(),
        case_store=case_store,
        pokb=pokb,
        execution_store=execution_store,
    )

    # Launch browser
    progress_bar = st.progress(0)
    status_text = st.empty()
    results_container = st.container()

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)

    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try:
            ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except:
            pass

    context = browser.new_context(**ctx_kw)
    page = context.new_page()

    # Navigate to target
    status_text.text("正在打开目标页面...")
    page.goto(target_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Check login
    if '/auth/login' in page.url:
        st.warning("需要登录。请在弹出的浏览器中完成登录，然后点击继续。")
        time.sleep(30)
        page.goto(target_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    # Execute cases
    results = []
    for i, case in enumerate(cases):
        progress = (i + 1) / len(cases)
        progress_bar.progress(progress)
        status_text.text(f"执行中: [{i+1}/{len(cases)}] {case.test_item[:40]}")

        # Navigate to page
        try:
            page.goto(target_url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2000)
        except:
            pass

        # Execute
        exec_result = executor.execute(case, runner_mode=runner_mode, page=page)
        result = exec_result["result"]

        results.append({
            "case_id": case.case_id,
            "test_item": case.test_item,
            "priority": case.priority,
            "result": result.result,
            "runner": result.runner_used,
            "steps": len(result.step_results),
            "passed": sum(1 for s in result.step_results if s.result == "通过"),
        })

    # Cleanup
    browser.close()
    pw.stop()
    case_store.close()
    execution_store.close()
    pokb.close()

    progress_bar.progress(1.0)
    status_text.text("执行完成!")

    # Display results
    with results_container:
        st.subheader("执行结果")

        passed = sum(1 for r in results if r["result"] == "通过")
        failed = sum(1 for r in results if r["result"] == "失败")
        total = len(results)

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("总用例", total)
        col2.metric("通过", passed)
        col3.metric("失败", failed)
        col4.metric("通过率", f"{passed/total*100:.0f}%" if total > 0 else "0%")

        # Results table
        for r in results:
            status = "✅" if r["result"] == "通过" else "❌"
            st.markdown(
                f"{status} **{r['case_id']}** | {r['test_item'][:30]} | "
                f"{r['passed']}/{r['steps']} steps | {r['runner']}"
            )

    # Save results
    out = PROJECT_ROOT / "data" / "ui_execution_results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


def _show_history_tab(reports: list):
    """Show exploration history."""
    st.subheader("探索历史")

    if not reports:
        st.info("暂无探索记录")
        return

    report_options = [
        f"#{r['id']} - {r['module_name']} ({r['created_at'][:10]})"
        for r in reports
    ]
    selected_idx = st.selectbox(
        "选择报告",
        range(len(report_options)),
        format_func=lambda i: report_options[i]
    )

    if selected_idx is not None:
        _display_report_detail(reports[selected_idx])


def _show_stats_tab(reports: list):
    """Show exploration statistics."""
    st.subheader("探索统计")

    if not reports:
        st.info("暂无探索数据")
        return

    total_reports = len(reports)
    total_test_points = 0
    total_cases = 0
    modules = set()

    for r in reports:
        modules.add(r["module_name"])
        try:
            tp = json.loads(r.get("test_points", "[]"))
            sc = json.loads(r.get("suggested_cases", "[]"))
            total_test_points += len(tp)
            total_cases += len(sc)
        except:
            pass

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("探索报告", total_reports)
    col2.metric("覆盖模块", len(modules))
    col3.metric("测试点总数", total_test_points)
    col4.metric("建议用例总数", total_cases)


def _run_exploration(url: str, module_name: str, max_depth: int) -> dict:
    """Run exploration using TestAgent."""
    try:
        from src.storage.exploration_store import ExplorationStore
        from src.storage.assertion_store import AssertionStore
        from src.storage.learning_store import LearningStore
        from src.agents.test_agent import TestAgent
        from unittest.mock import MagicMock

        db_path = str(PROJECT_ROOT / "data" / "platform.db")
        exploration_store = ExplorationStore(db_path=db_path)
        assertion_store = AssertionStore(db_path=db_path)
        learning_store = LearningStore(db_path=db_path)

        agent = TestAgent(
            case_store=MagicMock(),
            pokb=MagicMock(),
            rag_engine=MagicMock(),
            execution_store=MagicMock(),
            exploration_store=exploration_store,
            assertion_store=assertion_store,
            learning_store=learning_store,
        )

        result = agent.execute_mode("explore", url=url, module_name=module_name, max_depth=max_depth)

        exploration_store.close()
        assertion_store.close()
        learning_store.close()

        return result

    except Exception as e:
        st.error(f"探索失败: {e}")
        return {"module_name": module_name, "url": url, "pages_visited": 0,
                "test_points": [], "suggested_cases": [], "pokb_updates": [],
                "page_graph": {}, "error": str(e)}


def _load_cases():
    """Load test cases from database."""
    try:
        from src.storage.case_store import CaseStore
        db_path = str(PROJECT_ROOT / "data" / "platform.db")
        store = CaseStore(db_path=db_path)
        cases = store.list_all(limit=100)
        store.close()
        return cases
    except Exception as e:
        st.warning(f"加载用例失败: {e}")
        return []


def _display_results(result: dict):
    """Display exploration results."""
    st.divider()
    st.subheader("探索结果")

    if result.get("error"):
        st.error(f"探索出错: {result['error']}")
        return

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("发现页面", result.get("pages_visited", 0))
    col2.metric("测试点", len(result.get("test_points", [])))
    col3.metric("建议用例", len(result.get("suggested_cases", [])))
    col4.metric("POKB更新", len(result.get("pokb_updates", [])))

    if result.get("test_points"):
        with st.expander(f"📋 测试点 ({len(result['test_points'])})", expanded=True):
            for i, tp in enumerate(result["test_points"][:20], 1):
                priority = tp.get("priority_hint", "P2")
                desc = tp.get("description", "")
                st.markdown(f"**{i}. [{priority}]** {desc}")

    if result.get("suggested_cases"):
        with st.expander(f"📝 建议用例 ({len(result['suggested_cases'])})"):
            for case in result["suggested_cases"][:20]:
                priority = case.get("priority", "P2")
                test_item = case.get("test_item", "")
                st.markdown(f"- **[{priority}]** {test_item}")

            # Save to cases button
            if st.button("💾 保存到用例库", key="save_suggested_cases"):
                saved = _save_suggested_cases(
                    result["suggested_cases"],
                    result.get("module_name", "")
                )
                st.success(f"已保存 {len(saved)} 条用例到用例库")
                st.rerun()


def _display_report_detail(report: dict):
    """Display detailed report information."""
    st.markdown(f"### 报告 #{report['id']}")

    col1, col2 = st.columns(2)
    with col1:
        st.markdown(f"**模块**: {report['module_name']}")
        st.markdown(f"**URL**: {report['url']}")
    with col2:
        st.markdown(f"**创建时间**: {report['created_at']}")

    try:
        test_points = json.loads(report.get("test_points", "[]"))
        if test_points:
            st.subheader(f"测试点 ({len(test_points)})")
            for i, tp in enumerate(test_points[:30], 1):
                priority = tp.get("priority_hint", "P2")
                desc = tp.get("description", "")
                st.markdown(f"**{i}. [{priority}]** {desc}")
    except:
        pass


def _load_reports() -> list:
    """Load exploration reports from database."""
    try:
        from src.storage.exploration_store import ExplorationStore
        db_path = str(PROJECT_ROOT / "data" / "platform.db")
        store = ExplorationStore(db_path=db_path)
        reports = store.list_recent(limit=50)
        store.close()
        return reports
    except Exception as e:
        st.warning(f"加载报告失败: {e}")
        return []


def _save_suggested_cases(suggested_cases: list, module_name: str) -> list:
    """Save suggested cases to CaseStore with LLM refinement."""
    from src.storage.case_store import CaseStore
    from src.storage.case_model import TestCase, TestStep
    from src.ai.llm_client import LLMClient

    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)
    llm = LLMClient()

    saved_ids = []
    for case_data in suggested_cases:
        try:
            # Use LLM to expand the simple test point into detailed steps
            system = """你是一位测试工程师。请将简单的测试点扩展为3-5个具体操作步骤。
输出 JSON 格式：
{
    "preconditions": "详细前置条件",
    "test_steps": [
        {"step": 1, "action": "操作描述", "action_type": "click/fill/wait/assert", "data": "测试数据"}
    ],
    "expected_result": "详细预期结果"
}"""

            user = f"""测试点: {case_data.get('test_item', '')}
模块: {module_name}
优先级: {case_data.get('priority', 'P2')}
简单预期: {case_data.get('expected_result', '')}

请生成3-5个具体操作步骤。"""

            response = llm.chat(system=system, user=user, temperature=0.3, max_tokens=1024)

            # Parse LLM response
            try:
                refined = json.loads(response)
            except:
                import re
                match = re.search(r'\{[\s\S]*\}', response)
                refined = json.loads(match.group(0)) if match else {}

            # Build steps
            steps = []
            for s in refined.get("test_steps", []):
                steps.append(TestStep(
                    step=s.get("step", 1),
                    action=s.get("action", ""),
                    data=s.get("data", ""),
                    expected=s.get("expected", ""),
                    action_type=s.get("action_type", ""),
                ))

            if not steps:
                # Fallback: use the original test_item as single step
                steps = [TestStep(step=1, action=case_data.get("test_item", ""))]

            # Create TestCase
            case = TestCase(
                sub_function=case_data.get("sub_function", ""),
                test_item=case_data.get("test_item", ""),
                priority=case_data.get("priority", "P2"),
                preconditions=refined.get("preconditions", f"已登录系统，已进入{module_name}页面"),
                test_steps=steps,
                expected_result=refined.get("expected_result", case_data.get("expected_result", "")),
                module_path=module_name,
                case_type="功能测试",
                source_type="AI探索生成",
                review_status="待评审",
            )

            case_id = case_store.insert(case)
            saved_ids.append(case_id)

        except Exception as e:
            st.warning(f"保存用例失败: {e}")
            continue

    case_store.close()
    return saved_ids
