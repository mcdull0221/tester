"""Phase 5 — Execution Scheduler with concurrent worker pool.

Replaces the sequential for-loop in cmd_test_plan_run with a ThreadPoolExecutor.
Each worker gets independent store connections and browser instance.

Design:
- ThreadPoolExecutor (I/O-bound: browser + SQLite)
- Per-worker: own PageObjectKB, WebTestRunner, DataPreparer/Cleaner
- Shared DBs with WAL mode (enabled in Step 1) — safe for concurrent reads
- Progress tracking via threading.Lock
- Error isolation: single worker crash doesn't affect others
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional
from uuid import uuid4

from loguru import logger

from src.storage.case_model import TestCase
from src.storage.case_model import ExecutionResult


@dataclass
class PlanExecutionSummary:
    """Aggregated result of a plan execution."""
    plan_id: str
    plan_name: str = ""
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    duration_ms: int = 0
    session_id: str = ""
    details: list[dict] = field(default_factory=list)
    """Per-case details: {case_id, exec_id, result, duration_ms, bug_id}"""

    @property
    def pass_rate(self) -> float:
        if self.total == 0:
            return 0.0
        return round(self.passed / self.total * 100, 1)


class ExecutionScheduler:
    """ThreadPool-based concurrent test executor.

    Usage:
        scheduler = ExecutionScheduler(max_workers=3)
        summary = scheduler.run_plan(plan_id)
        scheduler.close()
    """

    def __init__(
        self,
        max_workers: int = 4,
        headless: bool = True,
        viewport_width: int = 1920,
        viewport_height: int = 1080,
        screenshot_dir: str = "data/screenshots",
        db_path: str = "data/platform.db",
        pokb_path: str = "data/pokb.db",
        browser_type: str = "chromium",
        base_url: str = "http://localhost:8501/",
        on_case_done: Optional[Callable[[str, str, int], None]] = None,
        runner_type: str = "pokb",
        midscene_config: dict | None = None,
    ):
        self._max_workers = max_workers
        self._headless = headless
        self._viewport_width = viewport_width
        self._viewport_height = viewport_height
        self._screenshot_dir = screenshot_dir
        self._db_path = db_path
        self._pokb_path = pokb_path
        self._browser_type = browser_type
        self._base_url = base_url
        self._on_case_done = on_case_done
        self._lock = threading.Lock()
        self._runner_type = runner_type
        self._midscene_config = midscene_config

    def run_plan(self, plan_id: str) -> PlanExecutionSummary:
        """Execute all cases in a test plan concurrently.

        Args:
            plan_id: The plan ID from PlanStore.

        Returns:
            PlanExecutionSummary with aggregated results.
        """
        from src.storage.plan_store import PlanStore
        from src.storage.case_store import CaseStore

        plan_store = PlanStore(self._db_path)
        try:
            plan = plan_store.get(plan_id)
            if not plan:
                logger.warning(f"[Scheduler] Plan not found: {plan_id}")
                return PlanExecutionSummary(
                    plan_id=plan_id,
                    plan_name="",
                    total=0, passed=0, failed=0, skipped=0,
                )

            # Transition to 执行中
            try:
                plan_store.update_status(plan_id, "执行中")
            except ValueError:
                pass  # May already be 执行中

            case_ids = plan["case_ids"]
            if not case_ids:
                plan_store.update_status(plan_id, "已完成")
                return PlanExecutionSummary(
                    plan_id=plan_id,
                    plan_name=plan.get("plan_name", ""),
                    total=0,
                )

            # Load cases upfront (shared read, no race)
            case_store = CaseStore(self._db_path)
            cases: list[TestCase] = []
            skipped_ids: list[str] = []
            for cid in case_ids:
                case = case_store.get(cid)
                if case:
                    cases.append(case)
                else:
                    skipped_ids.append(cid)
            case_store.close()

            session_id = f"PLAN-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6]}"
            exec_env = f"{self._browser_type.capitalize()}-{'headless' if self._headless else 'headed'}/{self._viewport_width}x{self._viewport_height}"

            t_start = time.time()
            summary = PlanExecutionSummary(
                plan_id=plan_id,
                plan_name=plan.get("plan_name", ""),
                total=len(case_ids),
                skipped=len(skipped_ids),
                session_id=session_id,
            )

            # Execute concurrently
            with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
                futures = {
                    executor.submit(
                        self._execute_one,
                        case,
                        exec_env,
                        session_id,
                        i + 1,
                        len(cases),
                    ): case
                    for i, case in enumerate(cases)
                }

                for future in as_completed(futures):
                    case = futures[future]
                    try:
                        result_dict = future.result()
                        with self._lock:
                            if result_dict["result"] == "通过":
                                summary.passed += 1
                            elif result_dict["result"] == "跳过":
                                summary.skipped += 1
                            else:
                                summary.failed += 1
                            summary.details.append(result_dict)

                            if self._on_case_done:
                                self._on_case_done(
                                    result_dict["case_id"],
                                    result_dict["result"],
                                    result_dict["duration_ms"],
                                )
                    except Exception as e:
                        logger.error(f"Worker crashed for {case.case_id}: {e}")
                        with self._lock:
                            summary.failed += 1
                            summary.details.append({
                                "case_id": case.case_id,
                                "exec_id": "",
                                "result": "错误",
                                "duration_ms": 0,
                                "bug_id": "",
                                "fail_reason": f"Worker异常: {e}",
                            })

            summary.duration_ms = int((time.time() - t_start) * 1000)

            # Update plan stats
            plan_store.update_stats(
                plan_id,
                total=summary.total,
                passed=summary.passed,
                failed=summary.failed,
                skipped=summary.skipped,
                duration_ms=summary.duration_ms,
            )

            # Transition to 已完成
            try:
                plan_store.update_status(plan_id, "已完成")
            except ValueError:
                logger.warning(f"Plan {plan_id} status transition failed")

            return summary

        finally:
            plan_store.close_connection()

    def run_cases(self, cases: list[TestCase]) -> PlanExecutionSummary:
        """Execute a list of cases concurrently (without a plan).

        Args:
            cases: List of TestCase objects to execute.

        Returns:
            PlanExecutionSummary with aggregated results.
        """
        session_id = f"BATCH-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6]}"
        exec_env = f"Chromium-{'headless' if self._headless else 'headed'}/{self._viewport_width}x{self._viewport_height}"

        t_start = time.time()
        summary = PlanExecutionSummary(
            plan_id="",
            plan_name="批量执行",
            total=len(cases),
            session_id=session_id,
        )

        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            futures = {
                executor.submit(
                    self._execute_one,
                    case,
                    exec_env,
                    session_id,
                    i + 1,
                    len(cases),
                ): case
                for i, case in enumerate(cases)
            }

            for future in as_completed(futures):
                case = futures[future]
                try:
                    result_dict = future.result()
                    with self._lock:
                        if result_dict["result"] == "通过":
                            summary.passed += 1
                        elif result_dict["result"] == "跳过":
                            summary.skipped += 1
                        else:
                            summary.failed += 1
                        summary.details.append(result_dict)
                except Exception as e:
                    logger.error(f"Worker crashed for {case.case_id}: {e}")
                    with self._lock:
                        summary.failed += 1
                        summary.details.append({
                            "case_id": case.case_id,
                            "exec_id": "",
                            "result": "错误",
                            "duration_ms": 0,
                            "bug_id": "",
                            "fail_reason": f"Worker异常: {e}",
                        })

        summary.duration_ms = int((time.time() - t_start) * 1000)
        return summary

    # ── Per-Worker Execution ──────────────────────────────────

    def _execute_one(
        self,
        case: TestCase,
        exec_env: str,
        session_id: str,
        index: int,
        total: int,
    ) -> dict:
        """Execute a single test case in its own worker context.

        Each worker creates fresh connections — critical for thread safety.
        All errors are caught here to ensure a valid result dict is always returned.
        """
        case_id = getattr(case, 'case_id', '?')
        try:
            return self._execute_one_impl(case, exec_env, session_id, index, total)
        except Exception as e:
            logger.error(f"[{index}/{total}] ✗ {case_id}: Worker崩溃 — {type(e).__name__}: {e}")
            return {
                "case_id": case_id,
                "exec_id": "",
                "result": "错误",
                "duration_ms": 0,
                "bug_id": "",
                "fail_reason": f"{type(e).__name__}: {e}",
            }

    def _execute_one_impl(
        self,
        case: TestCase,
        exec_env: str,
        session_id: str,
        index: int,
        total: int,
    ) -> dict:
        """Inner implementation — all setup and execution logic.

        Uses a per-thread SessionManager so that multiple cases in the same
        worker share one browser and avoid repeated login.
        """
        # ── Windows: ensure ProactorEventLoop for Playwright subprocess ──
        import sys as _sys
        if _sys.platform == 'win32':
            import asyncio as _asyncio
            _policy_type = type(_asyncio.get_event_loop_policy()).__name__
            if 'Proactor' not in _policy_type:
                try:
                    _asyncio.set_event_loop_policy(_asyncio.WindowsProactorEventLoopPolicy())
                except Exception:
                    pass

        from src.drivers.pokb import PageObjectKB
        from src.drivers.web_driver import WebTestRunner
        from src.drivers.login_manager import LoginManager
        from src.drivers.session_manager import SessionManager
        from src.drivers.data_preparer import DataPreparer
        from src.drivers.data_cleaner import DataCleaner
        from src.storage.case_store import CaseStore
        from src.storage.execution_store import ExecutionStore
        from src.storage.defect_store import DefectStore
        from src.integrations.feishu_client import FeishuNotifier
        from src.integrations.feishu_app_client import FeishuAppClient
        import os as _os

        # ── Per-worker connections ──
        pokb = PageObjectKB(self._pokb_path)
        case_store = CaseStore(self._db_path)
        exec_store = ExecutionStore(self._db_path)
        defect_store = DefectStore(self._db_path)
        preparer = DataPreparer()
        cleaner = DataCleaner()
        login_mgr = LoginManager(base_url=self._base_url)

        # ── Per-worker SessionManager (shared browser) ──
        session = SessionManager(
            headless=self._headless,
            viewport={"width": self._viewport_width, "height": self._viewport_height},
            browser_type=self._browser_type,
            base_url=self._base_url,
            login_manager=login_mgr,
        )
        session.start()

        # ── Execute based on runner_type ──
        data_ctx = None
        try:
            if self._runner_type == "midscene":
                # Unified path: use Node.js subprocess (same as single-case execution)
                from src.drivers.midscene_yaml import run_midscene_subprocess
                cdp_ep = getattr(session, 'cdp_endpoint', None)
                result = run_midscene_subprocess(
                    case,
                    mode='cdp' if cdp_ep else 'playwright',
                    headed=not self._headless,
                    cdp_endpoint=cdp_ep,
                )
            elif self._runner_type == "api":
                # API path: pure HTTP, no browser needed
                from src.drivers.api_runner import ApiRunner
                from src.storage.api_step_store import ApiStepStore
                from src.storage.api_case_store import ApiCaseStore

                api_headers = {}
                if login_mgr and hasattr(login_mgr, "get_api_token"):
                    token = login_mgr.get_api_token()
                    if token:
                        api_headers["Authorization"] = f"Bearer {token}"
                api_step_store = ApiStepStore()
                api_details = api_step_store.get_all(case.case_id)

                # 回退：扩展表为空时从 ApiCase 表构造
                if not api_details:
                    api_store = ApiCaseStore(self._db_path)
                    api_case = api_store.get(case.case_id) if case.case_id else None
                    if api_case:
                        api_details = {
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

                runner = ApiRunner(
                    base_url=self._base_url,
                    default_headers=api_headers,
                    snapshot_store=api_step_store,
                )
                result = runner.execute_case(case, api_details=api_details)
            else:
                # POKB path: use Python Playwright runner
                runner = WebTestRunner(
                    pokb,
                    headless=self._headless,
                    viewport_width=self._viewport_width,
                    viewport_height=self._viewport_height,
                    screenshot_dir=self._screenshot_dir,
                    browser_type=self._browser_type,
                    base_url=self._base_url,
                    login_manager=login_mgr,
                )
                data_ctx = preparer.prepare(case)
                result = runner.execute_case(case, session_manager=session)

            exec_id = exec_store.insert_from_result(
                result, exec_env=exec_env, exec_by='cli', session_id=session_id,
            )

            is_pass = result.result == '通过'
            case_store.update_execution_stats(
                case.case_id,
                datetime.now(timezone.utc).isoformat(),
                exec_env, is_pass,
            )

            bug_id = ""
            if not is_pass and result.result != "跳过":
                bug_id = defect_store.insert(
                    bug_title=f"[批量执行] {case.case_id} 执行失败: {case.test_item[:60]}",
                    severity='一般' if result.result == '失败' else '严重',
                    priority=case.priority,
                    description=f"Session: {session_id}\n执行ID: {exec_id}\n"
                               f"失败原因: {result.fail_reason}",
                    case_id=case.case_id,
                    exec_id=exec_id,
                    module_path=case.module_path,
                )
                exec_store.link_bug(exec_id, bug_id)

                # ── Feishu notification (app-first, webhook fallback) ──
                if bug_id:
                    try:
                        from src.utils.config import get_notification_config
                        notif_cfg = get_notification_config()
                        if notif_cfg.get("on_bug_created", False):
                            msg_id = _send_defect_notification(
                                bug_id=bug_id,
                                title=case.test_item[:60],
                                severity='一般' if result.result == '失败' else '严重',
                                case_id=case.case_id,
                                exec_id=exec_id,
                                db_path=self._db_path,
                            )
                            if msg_id:
                                defect_store.update_feishu_msg_id(bug_id, msg_id)
                            else:
                                logger.warning(f"    飞书通知发送失败: {bug_id}")
                        else:
                            logger.debug(f"    通知已关闭(on_bug_created=false)，跳过: {bug_id}")
                    except Exception as e:
                        logger.warning(f"    飞书通知异常: {bug_id} - {e}")

            cleaner.cleanup(data_ctx)

            icon = '+' if is_pass else '-'
            logger.info(
                f"[{index}/{total}] {icon} {case.case_id}: {result.result} "
                f"({result.duration_ms}ms)"
            )

            return {
                "case_id": case.case_id,
                "exec_id": exec_id,
                "result": result.result,
                "duration_ms": result.duration_ms,
                "bug_id": bug_id,
                "fail_reason": result.fail_reason if not is_pass else "",
            }

        finally:
            # Clean up per-worker resources
            try:
                session.stop()
            except Exception:
                pass
            try:
                pokb.close()
            except Exception:
                pass
            try:
                case_store.close()
            except Exception:
                pass
            try:
                exec_store.close()
            except Exception:
                pass
            try:
                defect_store.close()
            except Exception:
                pass

    def close(self) -> None:
        """No-op: all connections are per-worker and closed in finally."""
        pass


def _send_defect_notification(
    bug_id: str, title: str, severity: str, *,
    case_id: str = "", exec_id: str = "", db_path: str = "data/platform.db",
) -> Optional[str]:
    """Send defect notification via Feishu App (preferred) or webhook fallback.

    Returns message_id on success, None if both channels fail.
    """
    import json as _json
    import os as _os

    sev_emoji = {"致命": "🔴", "严重": "🟠", "一般": "🟡", "建议": "🟢"}.get(severity, "📌")

    # Build card content
    lines = [
        f"{sev_emoji} **新缺陷已创建**",
        "",
        f"**编号**: {bug_id}",
        f"**标题**: {title[:100]}",
        f"**严重程度**: {severity}",
    ]

    # Add test case details if available
    if case_id:
        from src.engines.defect_loop import _build_case_detail_lines
        detail_lines = _build_case_detail_lines(case_id, exec_id, db_path)
        if detail_lines:
            lines.extend(["", "---", "", *detail_lines])

    actions = [
        {
            "tag": "button",
            "text": {"tag": "plain_text", "content": "✅ 已修复"},
            "type": "primary",
            "value": _json.dumps({"action": "accept", "bug_id": bug_id}),
        },
    ]

    elements: list[dict] = [
        {"tag": "markdown", "content": "\n".join(lines)},
        {"tag": "action", "actions": actions},
        {"tag": "hr"},
        {
            "tag": "note",
            "elements": [
                {
                    "tag": "plain_text",
                    "content": f"智能体自动化测试平台 | {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}",
                }
            ],
        },
    ]

    card = {
        "header": {
            "title": {"tag": "plain_text", "content": f"{sev_emoji} 新缺陷: {title[:60]}"},
            "template": "blue",
        },
        "elements": elements,
    }

    # Channel 1: Feishu App (preferred — sends as the app, not webhook bot)
    from src.integrations.feishu_app_client import FeishuAppClient
    app = FeishuAppClient()
    if app.is_configured and _os.getenv("FEISHU_CHAT_ID"):
        msg_id = app.send_card_to_chat(card)
        if msg_id:
            logger.info(f"    飞书 App 通知已发送: {bug_id}")
            return msg_id

    # Channel 2: Webhook fallback (sends as custom bot)
    from src.integrations.feishu_client import FeishuNotifier
    notifier = FeishuNotifier()
    if notifier.is_configured:
        msg_id = notifier.send_card(card)
        if msg_id:
            logger.info(f"    飞书 Webhook 通知已发送: {bug_id}")
            return msg_id

    if not app.is_configured and not notifier.is_configured:
        logger.info(f"    飞书未配置，跳过通知: {bug_id}")

    return None
