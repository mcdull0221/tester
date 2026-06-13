"""Explorer page — autonomous exploratory testing."""
from __future__ import annotations
import streamlit as st
import json
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def show():
    """Render the Explorer page."""
    st.title("🔬 探索性测试")
    st.caption("给定 URL，AI 自动探索页面、理解交互、生成测试")

    tab_explore, tab_execute, tab_batch, tab_history = st.tabs([
        "🔍 自主探索", "▶️ 执行场景", "📦 批量探索", "📋 历史记录"
    ])

    with tab_explore:
        _show_explore_tab()

    with tab_execute:
        _show_execute_tab()

    with tab_batch:
        _show_batch_tab()

    with tab_history:
        _show_history_tab()


def _show_explore_tab():
    """Show exploration configuration."""
    st.subheader("探索配置")

    with st.form("explore_form"):
        col1, col2 = st.columns(2)
        with col1:
            url = st.text_input(
                "目标 URL",
                value="https://app.example.com/#/device/list/iot",
                help="输入要探索的平台 URL"
            )
            module_name = st.text_input(
                "模块名称",
                value="IOT设备",
                help="指定模块名"
            )
        with col2:
            max_depth = st.slider("最大探索深度", 1, 5, 1)
            headless = st.checkbox("无头模式", value=False,
                                   help="关闭则显示浏览器窗口")

        submitted = st.form_submit_button("🔬 开始探索", type="primary")

    if submitted:
        with st.spinner("AI 正在探索页面..."):
            result = _run_exploration(url, module_name, max_depth, headless)
            st.session_state["exploration_result"] = result

    if "exploration_result" in st.session_state:
        _display_exploration_result(st.session_state["exploration_result"])


def _show_execute_tab():
    """Show scenario execution."""
    st.subheader("执行探索场景")

    # Load exploration scenarios
    scenarios = _load_exploration_scenarios()
    if not scenarios:
        st.info("暂无探索场景。请先在探索页面生成场景。")
        return

    # Select scenarios
    st.markdown("### 选择要执行的场景")
    case_options = [
        f"{c.case_id} | [{c.priority}] {c.test_item[:40]}"
        for c in scenarios
    ]

    selected_indices = st.multiselect(
        "选择场景",
        range(len(case_options)),
        format_func=lambda i: case_options[i],
        key="explorer_execute_cases"
    )

    if not selected_indices:
        st.info("请选择要执行的场景")
        return

    # Execute button
    if st.button("▶️ 开始执行", type="primary"):
        selected_cases = [scenarios[i] for i in selected_indices]
        _execute_scenarios(selected_cases)


def _show_batch_tab():
    """Show batch exploration configuration."""
    st.subheader("批量探索")
    st.caption("一次探索多个模块")

    with st.form("batch_form"):
        base_url = st.text_input(
            "基础 URL",
            value="https://app.example.com",
        )
        modules_text = st.text_area(
            "模块列表（每行一个）",
            value="设备中心\n订单中心\n用户中心",
            help="输入要探索的模块名称，每行一个"
        )
        max_depth = st.slider("探索深度", 1, 3, 1, key="batch_depth")

        submitted = st.form_submit_button("📦 开始批量探索", type="primary")

    if submitted:
        modules = [m.strip() for m in modules_text.split("\n") if m.strip()]
        if modules:
            with st.spinner(f"正在探索 {len(modules)} 个模块..."):
                result = _run_batch_exploration(base_url, modules, max_depth)
                st.session_state["batch_result"] = result

    if "batch_result" in st.session_state:
        _display_batch_result(st.session_state["batch_result"])


def _run_batch_exploration(base_url, modules, max_depth):
    """Run batch exploration."""
    try:
        from src.explorers.batch_explorer import BatchExplorer
        explorer = BatchExplorer()
        return explorer.explore_batch(base_url, modules, max_depth)
    except Exception as e:
        st.error(f"批量探索失败: {e}")
        return {"error": str(e)}


def _display_batch_result(result):
    """Display batch exploration results."""
    st.divider()
    st.subheader("批量探索结果")

    if result.get("error"):
        st.error(f"探索出错: {result['error']}")
        return

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("模块数", result.get("modules", 0))
    col2.metric("成功", result.get("successful", 0))
    col3.metric("总页面", result.get("total_pages", 0))
    col4.metric("总场景", result.get("total_scenarios", 0))

    # Details table
    if result.get("details"):
        st.dataframe(result["details"])

    # Export button
    if st.button("📥 导出批量结果为 JSON", key="export_batch_json"):
        export_data = json.dumps(result, ensure_ascii=False, indent=2)
        st.download_button(
            "下载 JSON",
            export_data,
            file_name="batch_exploration_result.json",
            mime="application/json",
        )


def _show_history_tab():
    """Show exploration history."""
    st.subheader("探索历史")

    # Load from exploration store
    try:
        from src.storage.exploration_store import ExplorationStore
        db_path = str(PROJECT_ROOT / "data" / "platform.db")
        store = ExplorationStore(db_path=db_path)
        reports = store.list_recent(limit=20)
        store.close()

        if not reports:
            st.info("暂无探索记录")
            return

        for report in reports:
            with st.expander(f"#{report['id']} - {report['module_name']} ({report['created_at'][:10]})"):
                st.markdown(f"**URL**: {report['url']}")

                # Parse test points
                try:
                    tp = json.loads(report.get("test_points", "[]"))
                    if tp:
                        st.markdown(f"**测试点**: {len(tp)} 个")
                except:
                    pass

                # Parse scenarios
                try:
                    sc = json.loads(report.get("suggested_cases", "[]"))
                    if sc:
                        st.markdown(f"**场景**: {len(sc)} 个")
                        for s in sc[:3]:
                            name = s.get("name", "")
                            steps = s.get("steps", [])
                            st.markdown(f"  - {name} ({len(steps)} 步)")
                except:
                    pass

    except Exception as e:
        st.error(f"加载历史失败: {e}")


def _run_exploration(url, module_name, max_depth, headless):
    """Run exploration using ExplorerAgent."""
    try:
        from src.explorers.explorer_agent import ExplorerAgent
        agent = ExplorerAgent(headless=headless)
        result = agent.explore_url(url, module_name, max_depth)

        # Save scenarios to CaseStore
        if result.get("scenarios"):
            saved = _save_scenarios_to_store(result["scenarios"], module_name, url)
            result["saved_cases"] = saved

        return result
    except Exception as e:
        st.error(f"探索失败: {e}")
        return {"error": str(e)}


def _save_scenarios_to_store(scenarios, module_name, url):
    """Save scenarios to CaseStore."""
    from src.storage.case_store import CaseStore
    from src.storage.case_model import TestCase, TestStep

    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)

    saved_ids = []
    for sc in scenarios:
        try:
            steps = []
            for s in sc.get("steps", []):
                steps.append(TestStep(
                    step=s.get("step", 1),
                    action=s.get("action", ""),
                    action_type=s.get("action_type", ""),
                    data=s.get("data", ""),
                    expected=s.get("expected", ""),
                ))

            case = TestCase(
                sub_function=sc.get("name", ""),
                test_item=sc.get("description", "") or sc.get("name", ""),
                priority=sc.get("priority", "P1"),
                preconditions=f"已登录系统，已进入{module_name}页面",
                test_steps=steps,
                expected_result=steps[-1].expected if steps else "",
                module_path=module_name,
                case_type="功能测试",
                source_type="AI探索生成",
                review_status="待评审",
                scenario_type="scenario",
                remark=f"Generated from exploration of {url}",
            )

            case_id = case_store.insert(case)
            saved_ids.append(case_id)
        except Exception as e:
            st.warning(f"保存场景失败: {e}")

    case_store.close()
    return saved_ids


def _load_exploration_scenarios():
    """Load exploration scenarios from CaseStore."""
    try:
        from src.storage.case_store import CaseStore
        db_path = str(PROJECT_ROOT / "data" / "platform.db")
        store = CaseStore(db_path=db_path)
        all_cases = store.list_all(limit=100)
        store.close()
        return [c for c in all_cases if getattr(c, "source_type", "") == "AI探索生成"]
    except:
        return []


def _execute_scenarios(scenarios):
    """Execute selected scenarios with hybrid mode."""
    from src.storage.case_store import CaseStore
    from src.agents.executor_handler import ExecutorHandler
    from src.drivers.pokb import PageObjectKB
    from src.storage.execution_store import ExecutionStore
    from unittest.mock import MagicMock
    from playwright.sync_api import sync_playwright

    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)
    execution_store = ExecutionStore(db_path=db_path)
    pokb = PageObjectKB(db_path="data/pokb.db")

    executor = ExecutorHandler(
        agent=MagicMock(),
        case_store=case_store,
        pokb=pokb,
        execution_store=execution_store,
    )

    # Get target URL from first case
    target_url = "https://app.example.com/#/device/list/iot"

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

    # Navigate and check login
    status_text.text("正在打开目标页面...")
    page.goto(target_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    current_url = page.url
    if '/auth/login' in current_url or '/auth/qrcode-login' in current_url:
        login_url = "https://app.example.com/#/auth/login"
        page.goto(login_url, wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        st.warning("请在浏览器中完成登录，然后等待自动继续...")
        import time
        start_time = time.time()
        while time.time() - start_time < 120:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                try:
                    storage_state = context.storage_state()
                    auth_path.write_text(json.dumps(storage_state, ensure_ascii=False, indent=2), encoding='utf-8')
                except:
                    pass
                break
            time.sleep(2)
        page.goto(target_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    # Execute scenarios
    results = []
    for i, case in enumerate(scenarios):
        progress = (i + 1) / len(scenarios)
        progress_bar.progress(progress)
        status_text.text(f"执行中: [{i+1}/{len(scenarios)}] {case.test_item[:40]}")

        try:
            page.goto(target_url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2000)
        except:
            pass

        exec_result = executor.execute(case, runner_mode="hybrid", page=page)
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
        col1.metric("总场景", total)
        col2.metric("通过", passed)
        col3.metric("失败", failed)
        col4.metric("通过率", f"{passed/total*100:.0f}%" if total > 0 else "0%")

        for r in results:
            status = "✅" if r["result"] == "通过" else "❌"
            st.markdown(
                f"{status} **{r['case_id']}** | {r['test_item'][:30]} | "
                f"{r['passed']}/{r['steps']} steps | {r['runner']}"
            )


def _display_exploration_result(result):
    """Display exploration results."""
    st.divider()
    st.subheader("探索结果")

    if result.get("error"):
        st.error(f"探索出错: {result['error']}")
        return

    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("访问页面", result.get("pages_visited", 0))
    col2.metric("发现交互", len(result.get("interactions", [])))
    col3.metric("生成场景", len(result.get("scenarios", [])))
    col4.metric("保存用例", len(result.get("saved_cases", [])))

    # Page analysis
    if result.get("analysis"):
        with st.expander("📊 页面分析", expanded=True):
            analysis = result["analysis"]
            col1, col2, col3 = st.columns(3)
            col1.metric("页面类型", analysis.get("page_type", ""))
            col2.metric("复杂度", f"{analysis.get('complexity_score', 0):.2f}")
            col3.metric("元素数", analysis.get("element_count", 0))

    # Interactions
    if result.get("interactions"):
        with st.expander(f"🔗 发现的交互 ({len(result['interactions'])})"):
            for inter in result["interactions"][:20]:
                st.markdown(f"- **{inter.get('name', '')}** ({inter.get('action_type', '')})")

    # Dependencies
    if result.get("dependencies"):
        with st.expander(f"🔗 交互依赖 ({len(result['dependencies'])})"):
            for dep in result["dependencies"][:10]:
                st.markdown(f"- {dep.get('source', '')} → {dep.get('target', '')} ({dep.get('dependency_type', '')})")

    # Scenarios
    if result.get("scenarios"):
        with st.expander(f"📝 生成的测试场景 ({len(result['scenarios'])})", expanded=True):
            for sc in result["scenarios"]:
                name = sc.get("name", "")
                priority = sc.get("priority", "")
                steps = sc.get("steps", [])
                st.markdown(f"**[{priority}] {name}** ({len(steps)} 步)")
                for s in steps[:3]:
                    action = s.get("action", "")
                    st.markdown(f"  - {s.get('step', '?')}. {action[:50]}")
                if len(steps) > 3:
                    st.caption(f"  ... 还有 {len(steps)-3} 步")

    # Saved cases
    if result.get("saved_cases"):
        st.success(f"已保存 {len(result['saved_cases'])} 个场景到用例库")
        st.caption(f"用例编号: {', '.join(result['saved_cases'])}")

    # Report export
    st.divider()
    st.subheader("导出报告")
    col1, col2 = st.columns(2)
    with col1:
        json_data = json.dumps(result, ensure_ascii=False, indent=2)
        st.download_button(
            "📥 导出 JSON",
            json_data,
            file_name="exploration_result.json",
            mime="application/json",
            key="export_explore_json",
        )
    with col2:
        html_content = _generate_exploration_html_report(result)
        st.download_button(
            "📥 导出 HTML",
            html_content,
            file_name="exploration_report.html",
            mime="text/html",
            key="export_explore_html",
        )


def _generate_exploration_html_report(result):
    """Generate an HTML report from exploration results."""
    pages = result.get("pages_visited", 0)
    interactions = len(result.get("interactions", []))
    scenarios = result.get("scenarios", [])
    saved = len(result.get("saved_cases", []))

    scenarios_html = ""
    for sc in scenarios:
        steps_html = "".join(
            f"<li>{s.get('step', '?')}. {s.get('action', '')}</li>"
            for s in sc.get("steps", [])
        )
        scenarios_html += f"""
        <div class="scenario">
            <h4>[{sc.get('priority', '')}] {sc.get('name', '')}</h4>
            <p>{sc.get('description', '')}</p>
            <ol>{steps_html}</ol>
        </div>"""

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<title>探索性测试报告</title>
<style>
body {{ font-family: sans-serif; max-width: 900px; margin: 0 auto; padding: 20px; }}
h1 {{ color: #333; }}
.metric {{ display: inline-block; text-align: center; padding: 15px 25px; margin: 5px;
           background: #f0f2f6; border-radius: 8px; }}
.metric .value {{ font-size: 24px; font-weight: bold; }}
.metric .label {{ font-size: 12px; color: #666; }}
.scenario {{ background: #f9f9f9; padding: 12px; margin: 8px 0; border-radius: 6px; border-left: 4px solid #4CAF50; }}
</style>
</head>
<body>
<h1>🔬 探索性测试报告</h1>
<div class="metrics">
  <div class="metric"><div class="value">{pages}</div><div class="label">访问页面</div></div>
  <div class="metric"><div class="value">{interactions}</div><div class="label">发现交互</div></div>
  <div class="metric"><div class="value">{len(scenarios)}</div><div class="label">生成场景</div></div>
  <div class="metric"><div class="value">{saved}</div><div class="label">保存用例</div></div>
</div>
<h2>测试场景</h2>
{scenarios_html if scenarios_html else "<p>暂无场景</p>"}
</body>
</html>"""
