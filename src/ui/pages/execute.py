"""Execution page — single case and batch execution with live progress."""

import streamlit as st
from datetime import datetime, timezone
from pathlib import Path
import os
import json

from src.ui.components import section_header, status_badge

# Module-level session store for non-serializable Playwright objects
# SessionManager (Browser/Context/Page) cannot be stored in st.session_state
# because Streamlit may attempt to pickle them for session recovery.
_session_store: dict[str, object] = {}


def _infer_url_from_preconditions(case) -> str:
    """Try to infer target URL from case preconditions via PageRegistry.

    Returns inferred URL or empty string if nothing can be inferred.
    """
    preconditions = getattr(case, 'preconditions', '') or ''
    if not preconditions:
        return ""
    try:
        from src.drivers.page_registry import PageRegistry
        from src.drivers.precondition_parser import PreconditionParser
        registry = PageRegistry()
        parser = PreconditionParser(registry)
        return parser.infer_target_url(preconditions) or ""
    except Exception:
        return ""


def _build_api_details_from_case(case, db_path: str) -> dict[int, dict]:
    """从 ApiCase 表回退构造 api_details（当 api_step_details 为空时）。

    ApiCase 是单步骤用例，所以只构造 step_index=0 的一条详情。
    """
    from src.storage.api_case_store import ApiCaseStore
    api_store = ApiCaseStore(db_path)
    api_case = None
    if getattr(case, "case_id", ""):
        api_case = api_store.get(case.case_id)
    if not api_case:
        return {}

    return {
        0: {
            "api_method": api_case.method,
            "api_url": api_case.api_url,
            "api_headers": "",
            "api_body": api_case.json_params if api_case.json_params not in ("{}", "") else "",
            "api_query_params": api_case.url_params if api_case.url_params not in ("{}", "") else "",
            "api_expected_status": api_case.expected_status,
            "api_expected_body": api_case.expected_body,
            "api_extract": api_case.extract_params,
        }
    }


def show():
    st.title("▶️ 测试执行")

    from src.utils.config import load_config
    from src.cli.util import resolve_db_path, generate_session_id
    import argparse

    config = load_config()
    args = argparse.Namespace(db=None)
    db_path = resolve_db_path(args, config)

    tab_single, tab_batch, tab_api = st.tabs(["单用例执行", "批量执行", "API 接口执行"])

    with tab_single:
        _render_single_execute(db_path)
    with tab_batch:
        _render_batch_execute(db_path)
    with tab_api:
        _render_api_execute(db_path)


# ── Tab 1: Single Case Execution ──────────────────────────────

def _resume_execution_if_active(db_path: str):
    """Check st.session_state for an active execution phase and route accordingly.

    Needed because st.rerun() loses the button click context, so the phase
    transition code in _run_single_case() never runs on re-render.
    """
    for key in list(st.session_state.keys()):
        if key.endswith("_phase"):
            exec_key = key.replace("_phase", "")
            phase = st.session_state[key]
            if phase in ("waiting_login", "executing"):
                # Reconstruct needed state from saved execution params
                from src.storage.case_store import CaseStore
                case_store = CaseStore(db_path)
                case_id = exec_key.replace("exec_", "")
                case = case_store.get(case_id)
                case_store.close()
                if case:
                    browser_type = st.session_state.get(f"{exec_key}_browser", "chromium")
                    headed = st.session_state.get(f"{exec_key}_headed", False)
                    runner_type = st.session_state.get(f"{exec_key}_runner", "pokb")
                    _run_single_case(case, db_path, browser_type, headed, runner_type)
                return


def _render_single_execute(db_path: str):
    # ── Phase check: resume execution if rerunning mid-flow ──
    _resume_execution_if_active(db_path)

    section_header("单用例执行", "执行单条测试用例并查看实时日志")

    from src.storage.case_store import CaseStore
    from src.utils.config import get_target_url
    case_store = CaseStore(db_path)

    # Load case list for selectbox
    try:
        all_cases = case_store.list_all(limit=200)
        case_options = {f"{c.case_id}: {c.test_item[:50]}": c.case_id for c in all_cases}
    except Exception:
        case_options = {}

    col1, col2 = st.columns([3, 1])
    with col1:
        selected = st.selectbox(
            "选择用例",
            [""] + list(case_options.keys()),
            key="single_case_select",
            help="从列表中选择或下方直接输入用例编号",
        )
        manual_id = st.text_input(
            "或用例编号 (手动输入)",
            placeholder="TC-20260523-0001",
            key="single_case_manual",
        )
        target_url = st.text_input(
            "目标地址",
            placeholder=get_target_url(),
            key="single_target_url",
            help="测试目标 URL。留空使用用例自带地址或全局默认地址",
        )
    with col2:
        browser = st.selectbox("浏览器", ["chromium", "firefox", "webkit", "edge"], key="single_browser")
        headed = st.toggle("显示浏览器", value=False, key="single_headed",
                           help="开启可在屏幕上看到浏览器操作过程")
        record_api = st.toggle("📡 录制 API 请求", value=False, key="single_record_api",
                               help="执行过程中录制所有 API 请求，可在「录制审核」页面转为接口用例")
        runner_type = st.selectbox(
            "执行模式",
            ["pokb", "midscene", "bridge", "api"],
            format_func=lambda x: {
                "pokb": "⚡ 闪电模式 (POKB)",
                "midscene": "\U0001f441️ AI 视觉模式 (Midscene)",
                "bridge": "\U0001f310 Bridge 模式 (连接 Chrome)",
                "api": "\U0001f4e1 API 模式 (纯接口)",
            }[x],
            key="single_runner_type",
            help="闪电: 零LLM | AI视觉: Midscene视觉执行 | Bridge: 连接已登录Chrome | API: 纯接口自动化",
        )

    # Determine case_id
    case_id = ""
    if selected and selected in case_options:
        case_id = case_options[selected]
    elif manual_id:
        case_id = manual_id.strip()

    if not case_id:
        case_store.close()
        st.info("请选择一个用例或输入用例编号")
        return

    if st.button("▶️ 执行", type="primary", width="stretch", key="single_exec_btn"):
        case = case_store.get(case_id)
        case_store.close()

        if not case:
            st.error(f"用例 {case_id} 不存在")
            return

        runner_type = st.session_state.get("single_runner_type", "pokb")
        _run_single_case(case, db_path, browser, headed, runner_type)


def _run_single_case(case, db_path: str, browser_type: str, headed: bool, runner_type: str = "pokb"):
    """Execute a single test case with live log display.

    Uses st.session_state to manage the interactive login flow:
    - Phase "preflight": check auth, launch browser if needed
    - Phase "waiting_login": show "I'm logged in" button, keep browser open
    - Phase "executing": run the test case
    """
    from src.drivers.pokb import PageObjectKB
    from src.drivers.web_driver import WebTestRunner
    from src.drivers.midscene_runner import MidsceneRunner
    from src.drivers.login_manager import LoginManager
    from src.drivers.session_manager import SessionManager
    from src.drivers.data_preparer import DataPreparer
    from src.drivers.data_cleaner import DataCleaner
    from src.storage.execution_store import ExecutionStore
    from src.storage.defect_store import DefectStore
    from src.storage.case_store import CaseStore
    from src.ui.util import create_defect_for_failure, safe_store_call
    from src.cli.util import generate_session_id
    from src.utils.config import get_midscene_config, get_target_url

    pokb = PageObjectKB()
    exec_store = ExecutionStore(db_path)
    defect_store = DefectStore(db_path)
    case_store = CaseStore(db_path)

    log_container = st.empty()
    status_container = st.empty()

    case_id = case.case_id if hasattr(case, 'case_id') else case.get("case_id", "")
    test_item = case.test_item if hasattr(case, 'test_item') else case.get("test_item", "")

    # Build a unique key for this case execution
    exec_key = f"exec_{case_id}"

    # ── Phase router ──
    phase = st.session_state.get(f"{exec_key}_phase", "preflight")

    if phase == "waiting_login":
        _render_login_waiting(case_id, exec_key, status_container)
        pokb.close(); exec_store.close(); defect_store.close(); case_store.close()
        return

    if phase == "executing":
        _execute_case_impl(case, db_path, browser_type, headed, runner_type,
                          exec_key, log_container, status_container)
        pokb.close(); exec_store.close(); defect_store.close(); case_store.close()
        return

    # ── Phase "preflight": check auth and prepare ──

    # Bridge 模式跳过 preflight — 用用户自己的 Chrome，无需 Python 侧认证
    if runner_type == "bridge":
        st.session_state[f"{exec_key}_phase"] = "executing"
        st.session_state[f"{exec_key}_login_mgr"] = None
        st.session_state[f"{exec_key}_base_url"] = ""
        st.session_state[f"{exec_key}_browser"] = browser_type
        st.session_state[f"{exec_key}_headed"] = headed
        st.session_state[f"{exec_key}_runner"] = runner_type
        st.rerun()

    # Resolve base_url
    target_from_case = getattr(case, 'target_url', '') or ''
    target_from_ui = st.session_state.get("single_target_url", "")
    inferred = _infer_url_from_preconditions(case)
    base_url = target_from_case or inferred or target_from_ui or get_target_url()

    login_mgr = LoginManager(base_url=base_url)

    if login_mgr.is_configured() and not login_mgr.is_authenticated():
        if not headed:
            status_container.error(
                "🔐 **登录态已过期，无法在无头模式下自动登录**\n\n"
                "示例平台平台的滑块验证码无法自动通过。\n\n"
                "**解决方法（二选一）：**\n"
                "1. 开启「显示浏览器」后重新执行，在浏览器窗口中手动完成滑块验证\n"
                "2. 运行 `python scripts/crawl_full.py` 刷新登录态"
            )
            pokb.close(); exec_store.close(); defect_store.close(); case_store.close()
            return
        else:
            # Headed mode: launch browser, open login page, wait for user
            st.info("🔐 登录态已过期，正在打开浏览器等待手动登录...")
            session = SessionManager(
                headless=False,  # must be visible for manual login
                viewport={"width": 1920, "height": 1080},
                browser_type=browser_type,
                base_url=base_url,
                login_manager=login_mgr,
            )
            session.start()

            if session.is_waiting_for_login:
                # Browser is open on login page — switch to waiting phase
                st.session_state[f"{exec_key}_phase"] = "waiting_login"
                st.session_state[f"{exec_key}_browser"] = browser_type
                st.session_state[f"{exec_key}_headed"] = headed
                st.session_state[f"{exec_key}_runner"] = runner_type
                _session_store[exec_key] = session
                st.session_state[f"{exec_key}_login_mgr"] = login_mgr
                st.session_state[f"{exec_key}_base_url"] = base_url
                st.rerun()
            else:
                # Auto-detected login or no auth needed — proceed to execution
                _do_execute(case, db_path, browser_type, headed, runner_type,
                           session, login_mgr, base_url,
                           log_container, status_container)
    else:
        # Auth is valid or not needed — execute directly
        _do_execute(case, db_path, browser_type, headed, runner_type,
                   None, login_mgr, base_url,
                   log_container, status_container)

    pokb.close(); exec_store.close(); defect_store.close(); case_store.close()


def _render_login_waiting(case_id: str, exec_key: str, status_container):
    """Render the "waiting for login" UI with confirm/cancel buttons."""
    session = _session_store.get(exec_key)

    # Auto-detect: quick URL check (non-blocking, no network call)
    if session and session.is_waiting_for_login:
        auto_status = session.check_login_status()
        if auto_status == "logged_in":
            if session.confirm_login():
                st.session_state[f"{exec_key}_phase"] = "executing"
                st.rerun()

    st.info(
        "🔐 **请在浏览器窗口中完成登录**\n\n"
        "已为你打开示例平台登录页面。请完成滑块验证并点击登录，\n"
        "登录成功后回到此页面点击下方按钮继续执行。"
    )

    col1, col2 = st.columns(2)
    with col1:
        if st.button("✅ 我已完成登录", type="primary", width="stretch",
                     key=f"{exec_key}_confirm"):
            if session:
                if session.confirm_login():
                    st.session_state[f"{exec_key}_phase"] = "executing"
                    st.rerun()
                else:
                    # confirm_login failed — show details from last log line
                    status_container.error(
                        "登录态保存失败。请查看日志了解具体原因。常见原因：\n"
                        "1. 浏览器窗口被意外关闭\n"
                        "2. 登录超时后未成功（需要重新执行）\n"
                        "3. 登录页面的 context 连接异常\n\n"
                        "请取消后重新执行，如果问题持续请查看服务端日志。"
                    )
            else:
                status_container.error("会话已丢失，请取消后重新执行")

    with col2:
        if st.button("❌ 取消执行", width="stretch",
                     key=f"{exec_key}_cancel"):
            if session:
                try:
                    session.stop()
                except Exception:
                    pass
            # Clean up session store
            _session_store.pop(exec_key, None)
            # Clean up session_state
            for k in list(st.session_state.keys()):
                if k.startswith(exec_key):
                    del st.session_state[k]
            st.rerun()


def _do_execute(case, db_path, browser_type, headed, runner_type,
                session, login_mgr, base_url,
                log_container, status_container):
    """Create session if needed and run the case.

    Stores session in session_state for the "executing" phase.
    """
    case_id = case.case_id if hasattr(case, 'case_id') else case.get("case_id", "")
    exec_key = f"exec_{case_id}"

    # Create session if not provided (valid auth path)
    if session is None:
        from src.drivers.session_manager import SessionManager
        session = SessionManager(
            headless=not headed,
            viewport={"width": 1920, "height": 1080},
            browser_type=browser_type,
            base_url=base_url,
            login_manager=login_mgr,
        )
        session.start()

    _session_store[exec_key] = session
    st.session_state[f"{exec_key}_login_mgr"] = login_mgr
    st.session_state[f"{exec_key}_base_url"] = base_url
    st.session_state[f"{exec_key}_browser"] = browser_type
    st.session_state[f"{exec_key}_headed"] = headed
    st.session_state[f"{exec_key}_runner"] = runner_type
    st.session_state[f"{exec_key}_phase"] = "executing"
    st.rerun()


def _execute_case_impl(case, db_path, browser_type, headed, runner_type,
                       exec_key, log_container, status_container):
    """Execute the test case inside a worker thread to avoid asyncio conflicts.

    ALL Playwright calls (sync_playwright, CDP connect, browser launch) are
    dispatched to a worker thread where there is no asyncio event loop.
    """
    from src.drivers.pokb import PageObjectKB
    from src.drivers.web_driver import WebTestRunner
    from src.drivers.data_preparer import DataPreparer
    from src.drivers.data_cleaner import DataCleaner
    from src.drivers.session_manager import SessionManager, ExecutionSession, _run_in_worker_thread
    from src.storage.execution_store import ExecutionStore
    from src.storage.defect_store import DefectStore
    from src.storage.case_store import CaseStore
    from src.storage.case_model import ExecutionResult, StepResult
    from src.ui.util import create_defect_for_failure, safe_store_call
    from src.cli.util import generate_session_id
    from src.utils.config import get_midscene_config, get_target_url, load_config
    from datetime import datetime, timezone

    config = load_config()
    capture_screenshots = config.get('execution', {}).get('screenshot', {}).get('on_each_step', False)
    # capture_network 由 UI checkbox 控制，config 作为默认值

    pokb = PageObjectKB()
    exec_store = ExecutionStore(db_path)
    defect_store = DefectStore(db_path)
    case_store = CaseStore(db_path)

    session_mgr: SessionManager | None = _session_store.get(exec_key)
    login_mgr = st.session_state.get(f"{exec_key}_login_mgr")
    base_url = st.session_state.get(f"{exec_key}_base_url", "")

    case_id = case.case_id if hasattr(case, 'case_id') else case.get("case_id", "")
    test_item = case.test_item if hasattr(case, 'test_item') else case.get("test_item", "")

    try:
        data_ctx = None
        # ── Run ALL Playwright work in a worker thread ──
        def _execute_in_worker() -> dict:
            """Returns {result, exec_env, exec_by, session_id} or raises."""
            exec_session = None
            try:
                if session_mgr and session_mgr.cdp_endpoint:
                    auth_state = session_mgr.load_auth_state()
                    exec_session = ExecutionSession(
                        cdp_endpoint=session_mgr.cdp_endpoint,
                        auth_state=auth_state,
                        viewport={"width": 1920, "height": 1080},
                        debug=True,
                    )

                # Create runner
                result_created = False
                result = None
                import logging as _log
                _log.getLogger("execute").debug(f"runner_type={runner_type} session_mgr={type(session_mgr).__name__ if session_mgr else 'None'}")

                if runner_type in ("midscene", "bridge"):
                    # ── Node.js Midscene Runner (unified via shared function) ──
                    from src.drivers.midscene_yaml import run_midscene_subprocess

                    is_bridge = runner_type == "bridge"

                    # Show bridge mode instructions
                    if is_bridge:
                        st.info("🌐 **Bridge 模式**：请确保已在 Chrome 中安装 Midscene 插件并登录系统。点击执行后，Chrome 会弹出确认窗口，请点击 Allow。")

                    # Determine Node.js runner mode
                    if is_bridge:
                        npx_mode = 'bridge'
                    elif session_mgr and hasattr(session_mgr, 'cdp_endpoint') and session_mgr.cdp_endpoint:
                        npx_mode = 'cdp'
                    else:
                        npx_mode = "playwright-headed" if headed else "playwright"

                    # Determine CDP endpoint
                    cdp_ep = None
                    if npx_mode == 'cdp' and session_mgr and hasattr(session_mgr, 'cdp_endpoint'):
                        cdp_ep = session_mgr.cdp_endpoint

                    result = run_midscene_subprocess(
                        case,
                        mode=npx_mode,
                        headed=headed,
                        cdp_endpoint=cdp_ep,
                    )

                    # Skip the normal runner path
                    result_created = True

                elif runner_type == "api":
                    # ── API Runner (no browser needed) ──
                    from src.drivers.api_runner import ApiRunner
                    from src.storage.api_step_store import ApiStepStore
                    from src.storage.api_case_store import ApiCaseStore

                    api_headers = {}
                    if login_mgr and hasattr(login_mgr, "get_api_token"):
                        token = login_mgr.get_api_token()
                        if token:
                            api_headers["Authorization"] = f"Bearer {token}"

                    # 加载 API 步骤详情（扩展表）
                    api_step_store = ApiStepStore()
                    api_details = api_step_store.get_all(case.case_id)

                    # 回退：扩展表为空时从 ApiCase 表构造
                    if not api_details:
                        api_details = _build_api_details_from_case(case, db_path)

                    runner = ApiRunner(
                        base_url=base_url,
                        default_headers=api_headers,
                        snapshot_store=api_step_store,
                    )
                    result = runner.execute_case(case, api_details=api_details)
                    result_created = True

                else:
                    result_created = False

                # Normal runner path (pokb)
                cleaner = DataCleaner()
                data_ctx = None

                if not result_created:
                    preparer = DataPreparer()

                    data_ctx = preparer.prepare(case)

                    runner = WebTestRunner(
                        pokb, headless=not headed,
                        browser_type=browser_type,
                        base_url=base_url,
                        login_manager=login_mgr,
                        capture_step_screenshots=capture_screenshots,
                        capture_network=record_api,
                    )

                    result = runner.execute_case(case, session_manager=exec_session)
                    if data_ctx:
                        cleaner.cleanup(data_ctx) if data_ctx else None
                return {
                    "result": result,
                    "exec_env": f"{browser_type.capitalize()}-{'headed' if headed else 'headless'}/1920x1080",
                    "exec_by": "WebUI",
                    "session_id": generate_session_id("WEB"),
                }
            finally:
                if exec_session:
                    try:
                        exec_session.stop()
                    except Exception:
                        pass

        with st.spinner(f"执行中: {case_id} — {test_item[:60]} [{runner_type}]"):
            # Show stop button during execution
            stop_col1, stop_col2 = st.columns([3, 1])
            with stop_col2:
                if st.button("⏹ 停止执行", type="secondary", key=f"{exec_key}_stop",
                             help="终止当前正在运行的 Node.js 子进程"):
                    from src.drivers.midscene_yaml import stop_current_execution
                    stop_current_execution()
                    # Mark as stopped so rerun skips execution
                    st.session_state[f"{exec_key}_stopped"] = True
                    st.rerun()

            # Check if execution was stopped during a rerun
            if st.session_state.get(f"{exec_key}_stopped"):
                del st.session_state[f"{exec_key}_stopped"]
                st.session_state[f"{exec_key}_phase"] = "preflight"
                st.warning("执行已被用户终止")
                st.rerun()

            exec_data = _run_in_worker_thread(_execute_in_worker)

        result = exec_data["result"]
        exec_env = exec_data["exec_env"]
        exec_by = exec_data["exec_by"]
        sess_id = exec_data["session_id"]

        exec_id = exec_store.insert_from_result(
            result, exec_env=exec_env, exec_by=exec_by, session_id=sess_id
        )

        is_pass = result.result == "通过"
        safe_store_call(
            case_store.update_execution_stats,
            case_id,
            datetime.now(timezone.utc).isoformat(),
            exec_env,
            is_pass,
        )
        safe_store_call(case_store.update_actual_result, case_id, result.actual_result, is_pass)

        bug_id = None
        if result.result in ("失败", "错误"):
            bug_id = create_defect_for_failure(defect_store, case, exec_id, result)
            if bug_id:
                safe_store_call(exec_store.link_bug, exec_id, bug_id)

            cleaner.cleanup(data_ctx) if data_ctx else None

        # Display result
        log_lines = []
        for sr in result.step_results:
            icon = "✔" if sr.result == "通过" else "✘"
            log_lines.append(f"{icon} Step {sr.step}: {sr.result} ({sr.duration_ms}ms)")
            if sr.error:
                log_lines.append(f"   ↳ {sr.error[:150]}")

        log_container.code("\n".join(log_lines) if log_lines else "无步骤日志", language=None)

        if is_pass:
            msg = f"✅ 通过 — {result.duration_ms}ms | {len(result.step_results)} 步"
            if result.self_heal_events:
                msg += f" | 自愈 {result.self_heal_events} 次"
            if result.midscene_stats:
                s = result.midscene_stats
                msg += f" | 🤖 AI: {s['ai_calls']} ⚡ 缓存: {s['cache_hits']}/{s['total_steps']}"
            status_container.success(msg)
        else:
            msg = f"❌ {result.result} — {result.duration_ms}ms | 原因: {result.fail_reason[:200]}"
            if bug_id:
                msg += f" | 缺陷: {bug_id}"
            status_container.error(msg)

    except Exception as e:
        status_container.error(f"执行异常: {e}")
    finally:
        if session_mgr:
            try:
                session_mgr.stop()
            except Exception:
                pass
        # Clean up session store
        _session_store.pop(exec_key, None)
        # Clean up session_state
        for k in list(st.session_state.keys()):
            if k.startswith(exec_key):
                del st.session_state[k]
        pokb.close()
        exec_store.close()
        defect_store.close()
        case_store.close()


# ── Tab 2: Batch Execution ────────────────────────────────────

def _render_batch_execute(db_path: str):
    section_header("批量执行", "按模块或优先级批量执行测试用例")

    from src.storage.case_store import CaseStore
    from src.utils.config import get_target_url
    case_store = CaseStore(db_path)

    try:
        all_cases = case_store.list_all(status="启用", limit=200)
    except Exception:
        all_cases = []

    # Load cases — use hierarchical module filter with SQL prefix matching
    from src.ui.util import render_module_filter
    selected_module = render_module_filter(case_store, "exec", label="按模块")

    try:
        if selected_module:
            all_cases = case_store.get_by_module(selected_module)
        else:
            all_cases = case_store.list_all(status="启用", limit=200)
    except Exception:
        all_cases = []

    col1, col2, col3 = st.columns(3)
    with col1:
        # Placeholder to align layout — module filter already rendered above
        st.caption(" ")
    with col2:
        priorities = st.multiselect(
            "优先级", ["P0", "P1", "P2", "P3"],
            default=["P0", "P1"],
            key="batch_priority",
        )
    with col3:
        workers = st.number_input("并发数", min_value=1, max_value=8, value=2, key="batch_workers")

    batch_target_url = st.text_input(
        "目标地址",
        placeholder=get_target_url(),
        key="batch_target_url",
        help="批量执行的目标 URL。留空使用用例自带地址或全局默认地址",
    )

    col_a, col_b = st.columns(2)
    with col_a:
        browser = st.selectbox("浏览器", ["chromium", "firefox", "webkit", "edge"], key="batch_browser")
    with col_b:
        headed = st.toggle("显示浏览器", value=False, key="batch_headed")

    batch_runner_type = st.selectbox(
        "执行模式",
        ["pokb", "midscene", "bridge", "api"],
        format_func=lambda x: {
            "pokb": "⚡ 闪电模式 (POKB)",
            "midscene": "\U0001f441️ AI 视觉模式 (Midscene)",
            "bridge": "\U0001f310 Bridge 模式 (连接 Chrome)",
            "api": "\U0001f4e1 API 模式 (纯接口)",
        }[x],
        key="batch_runner_type",
        help="闪电: 零LLM | AI视觉: Midscene视觉执行 | Bridge: 连接已登录Chrome | API: 纯接口自动化",
    )

    # Filter cases by priority only (module already handled by SQL)
    filtered = all_cases
    if priorities:
        filtered = [c for c in filtered if (
            c.priority if hasattr(c, 'priority') else c.get("priority", "")
        ) in priorities]

    st.caption(f"匹配 {len(filtered)} 条用例")

    if not filtered:
        case_store.close()
        st.info("没有匹配的用例")
        return

    if st.button("▶️ 批量执行", type="primary", width="stretch", key="batch_exec_btn"):
        case_store.close()
        runner_type = st.session_state.get("batch_runner_type", "pokb")

        # ── Preflight: check auth before launching batch ──
        from src.drivers.login_manager import LoginManager
        batch_target = st.session_state.get("batch_target_url", "")
        preflight_url = batch_target or get_target_url()
        login_mgr = LoginManager(base_url=preflight_url)
        if login_mgr.is_configured() and not login_mgr.is_authenticated():
            if not headed:
                st.error(
                    "🔐 **登录态已过期，无法在无头模式下自动登录**\n\n"
                    "示例平台平台的滑块验证码无法自动通过。\n\n"
                    "**解决方法（二选一）：**\n"
                    "1. 开启「显示浏览器」后重新执行，在浏览器窗口中手动完成滑块验证\n"
                    "2. 运行 `python scripts/crawl_full.py` 刷新登录态"
                )
                return
            else:
                st.info("🔐 登录态已过期，批量执行时将打开浏览器等待手动登录...")

        _run_batch_execution(filtered, db_path, browser, headed, workers, runner_type)


def _run_batch_execution(cases, db_path: str, browser_type: str, headed: bool, max_workers: int, runner_type: str = "pokb"):
    """Execute cases concurrently with live progress."""
    from src.engines.execution_scheduler import ExecutionScheduler
    from src.utils.config import get_midscene_config, get_target_url

    total = len(cases)

    # Resolve base_url: case.target_url > precondition inferred > UI input > config default
    batch_target = st.session_state.get("batch_target_url", "")
    # For batch, use UI input as priority since batch covers multiple cases
    base_url = batch_target or get_target_url()

    kwargs = dict(
        max_workers=max_workers,
        headless=not headed,
        db_path=db_path,
        browser_type=browser_type,
        runner_type=runner_type,
        base_url=base_url,
    )
    if runner_type in ("midscene", "bridge"):
        kwargs["midscene_config"] = get_midscene_config()

    scheduler = ExecutionScheduler(**kwargs)

    try:
        with st.spinner(f"批量执行中 ({total} 条用例, {max_workers} 并发)..."):
            summary = scheduler.run_cases(cases)
        scheduler.close()

        passed = summary.passed
        failed = summary.failed
        skipped = summary.skipped
        pass_rate = summary.pass_rate

        # Show results
        col_p, col_f, col_s, col_r = st.columns(4)
        col_p.metric("✅ 通过", passed)
        col_f.metric("❌ 失败", failed)
        col_s.metric("⏭️ 跳过", skipped)
        col_r.metric("通过率", f"{pass_rate:.1f}%")

        # Warn if there are 0ms errors (likely browser/thread issues)
        zero_ms = [d for d in summary.details if d.get("duration_ms", 0) == 0 and d.get("result") == "错误"]
        if zero_ms:
            st.warning(f"⚠️ {len(zero_ms)} 条用例返回 0ms 错误，可能是浏览器启动失败")

        with st.expander("执行明细", expanded=False):
            for detail in summary.details:
                icon = "✅" if detail.get("result") == "通过" else "❌"
                fail_reason = detail.get("fail_reason", "")
                st.text(
                    f"{icon} {detail.get('case_id', '')} — "
                    f"{detail.get('result', '')} ({detail.get('duration_ms', 0)}ms)"
                )
                if fail_reason:
                    st.caption(f"  原因: {fail_reason[:200]}")
                if detail.get("bug_id"):
                    st.caption(f"  缺陷: {detail['bug_id']}")

    except Exception as e:
        st.error(f"批量执行异常: {e}")
    finally:
        try:
            scheduler.close()
        except Exception:
            pass


# ── Tab 3: API 接口执行 ─────────────────────────────────────

def _render_api_execute(db_path: str):
    """API 接口用例执行 — 纯 HTTP 请求，无需浏览器。"""
    from src.storage.api_case_store import ApiCaseStore

    api_store = ApiCaseStore(db_path)

    # 加载用例列表
    cases = api_store.list_all(limit=500)
    if not cases:
        st.info("暂无接口用例，请通过「AI 生成」页面创建")
        return

    case_options = {f"[{c.method}] {c.case_no}: {c.api_url}": c for c in cases}

    col1, col2 = st.columns([3, 1])
    with col1:
        selected_label = st.selectbox(
            "选择接口用例",
            [""] + list(case_options.keys()),
            key="api_exec_select",
        )
    with col2:
        st.metric("可用接口用例", len(cases))

    if not selected_label:
        return

    api_case = case_options[selected_label]

    # 显示用例详情
    st.subheader("📋 用例详情")
    col_a, col_b, col_c = st.columns(3)
    with col_a:
        st.write(f"**用例编号**: {api_case.case_no}")
        st.write(f"**模块**: {api_case.module}")
        st.write(f"**请求方式**: {api_case.method}")
    with col_b:
        st.write(f"**接口URL**: `{api_case.full_url}`")
        st.write(f"**预期状态码**: {api_case.expected_status}")
        st.write(f"**预期返回**: {api_case.expected_body[:80]}..." if len(api_case.expected_body) > 80 else f"**预期返回**: {api_case.expected_body}")
    with col_c:
        if api_case.json_params and api_case.json_params != "{}":
            st.write(f"**JSON 参数**: `{api_case.json_params[:80]}`")
        if api_case.url_params and api_case.url_params != "{}":
            st.write(f"**URL 参数**: `{api_case.url_params}`")

    # 执行配置
    st.divider()
    st.subheader("⚙️ 执行配置")

    col_base, col_timeout = st.columns(2)
    with col_base:
        base_url = st.text_input(
            "API 基地址",
            value=api_case.base_url or "",
            placeholder="如: https://api.example.com",
            key="api_exec_base_url",
        )
    with col_timeout:
        timeout = st.number_input("超时 (秒)", value=30, min_value=5, max_value=120, key="api_exec_timeout")

    # 请求头配置
    with st.expander("🔧 请求头配置", expanded=False):
        auth_token = st.text_input(
            "Authorization Token",
            value="bc0a3867a4b542e599d0bf59e16aa67a",
            placeholder="Bearer token 或 API Key",
            key="api_exec_auth_token",
            help="留空则不发送 Authorization 头",
        )
        custom_headers_text = st.text_area(
            "自定义请求头 (每行一个, 格式: Key: Value)",
            value="Accept: application/json, text/plain, */*\n"
                  "Accept-Language: zh-CN\n"
                  "Content-Type: application/json;charset=UTF-8\n"
                  "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/149.0.0.0 Safari/537.36 Edg/149.0.0.0",
            height=120,
            key="api_exec_headers",
            help="Connection/Sec-Fetch-* 等头由 httpx 自动管理，无需手动设置",
        )

    if st.button("▶️ 执行接口用例", type="primary", key="api_exec_btn"):
        # 解析请求头
        default_headers = {}
        if auth_token.strip():
            default_headers["Authorization"] = auth_token.strip()
        for line in custom_headers_text.strip().split("\n"):
            line = line.strip()
            if ":" in line:
                key, val = line.split(":", 1)
                default_headers[key.strip()] = val.strip()

        # 构建完整 URL
        url = api_case.full_url if api_case.api_url.startswith("http") else base_url.rstrip("/") + "/" + api_case.api_url.lstrip("/")

        # 解析参数
        try:
            json_body = json.loads(api_case.json_params) if api_case.json_params and api_case.json_params != "{}" else None
        except json.JSONDecodeError:
            json_body = api_case.json_params

        try:
            url_params = json.loads(api_case.url_params) if api_case.url_params and api_case.url_params != "{}" else None
        except json.JSONDecodeError:
            url_params = None

        # 发送请求
        import httpx
        import time

        t_start = time.time()

        try:
            with httpx.Client(timeout=float(timeout), verify=False, follow_redirects=True, headers=default_headers) as client:
                # 构建请求
                if api_case.method == "GET":
                    req = client.build_request("GET", url, params=url_params)
                elif api_case.method == "POST":
                    req = client.build_request("POST", url, json=json_body, params=url_params)
                elif api_case.method == "PUT":
                    req = client.build_request("PUT", url, json=json_body, params=url_params)
                elif api_case.method == "DELETE":
                    req = client.build_request("DELETE", url, params=url_params)
                elif api_case.method == "PATCH":
                    req = client.build_request("PATCH", url, json=json_body, params=url_params)
                else:
                    req = client.build_request(api_case.method, url, json=json_body, params=url_params)

                resp = client.send(req)
                duration_ms = int((time.time() - t_start) * 1000)

                # ── 请求详情 ──
                with st.expander("📤 请求详情", expanded=True):
                    st.write(f"**方法**: `{req.method}`")
                    st.write(f"**URL**: `{req.url}`")

                    if req.headers:
                        st.write("**请求头**:")
                        headers_display = {k: v for k, v in req.headers.items() if k not in ("host", "accept-encoding", "connection")}
                        st.json(headers_display)

                    if url_params:
                        st.write("**URL 参数 (Query)**:")
                        st.json(url_params)

                    if json_body:
                        st.write("**请求体 (JSON)**:")
                        st.json(json_body)
                    elif req.content:
                        st.write(f"**请求体**: {req.content.decode('utf-8', errors='replace')[:2000]}")

                # ── 响应详情 ──
                with st.expander("📥 响应详情", expanded=True):
                    st.write(f"**状态码**: `{resp.status_code}`")
                    st.write(f"**耗时**: `{duration_ms}ms`")

                    if resp.headers:
                        st.write("**响应头**:")
                        resp_headers = {k: v for k, v in resp.headers.items() if k in ("content-type", "content-length", "server", "x-request-id", "date")}
                        st.json(resp_headers)

                    st.write(f"**Content-Type**: `{resp.headers.get('content-type', 'N/A')}`")
                    st.write(f"**响应大小**: {len(resp.content)} bytes")

                    try:
                        resp_json = resp.json()
                        st.write("**响应体 (JSON)**:")
                        st.json(resp_json)
                    except Exception:
                        st.write("**响应体 (Text)**:")
                        st.text(resp.text[:2000])

                # ── 断言结果 ──
                st.divider()
                status_ok = resp.status_code == api_case.expected_status
                body_ok = True
                body_fail_reason = ""
                if api_case.expected_body:
                    body_ok = api_case.expected_body in resp.text
                    if not body_ok:
                        body_fail_reason = f"响应体中未找到: '{api_case.expected_body[:80]}'"

                passed = status_ok and body_ok

                col_pass, col_detail = st.columns([1, 2])
                with col_pass:
                    if passed:
                        st.success(f"✅ 测试通过 ({duration_ms}ms)")
                    else:
                        st.error(f"❌ 测试失败 ({duration_ms}ms)")
                with col_detail:
                    st.write("**断言明细**:")
                    check_status = "✅" if status_ok else "❌"
                    check_body = "✅" if body_ok else "❌"
                    st.write(f"{check_status} 状态码: 期望={api_case.expected_status} / 实际={resp.status_code}")
                    if api_case.expected_body:
                        st.write(f"{check_body} 响应体子串: '{api_case.expected_body[:80]}'")

        except httpx.ConnectError:
            st.error(f"❌ 连接失败: 无法连接到 `{url}`\n\n请检查 API 基地址和接口 URL 是否正确")
        except httpx.TimeoutException:
            st.error(f"❌ 请求超时 ({timeout}s): `{url}`")
        except Exception as e:
            st.error(f"❌ 执行异常: {e}")
