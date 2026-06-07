"""Phase 5 — Defect lifecycle loop engine.

Orchestrates the full defect lifecycle:
  1. Failure diagnosis → is this a bug?
  2. Auto-create defect → TAPD sync → Feishu notification
  3. Fix verification → acceptance → close or reopen

Connects DiagnosticAgent, DefectStore, TapdSyncService, FeishuNotifier,
and AcceptanceAgent into a coherent pipeline.
"""
from __future__ import annotations

import json as _json
import os as _os
from datetime import datetime, timezone

from loguru import logger
from src.utils.config import get_notification_config


def _build_case_detail_lines(
    case_id: str, exec_id: str, db_path: str = "data/platform.db"
) -> list[str]:
    """Build card content lines for test case details.

    Fetches preconditions, steps, expected result from CaseStore,
    and actual test result from ExecutionStore.

    Returns a list of markdown-formatted lines ready for card content.
    """
    lines: list[str] = []

    # Fetch case details
    if case_id:
        try:
            from src.storage.case_store import CaseStore
            case_store = CaseStore(db_path)
            case = case_store.get(case_id)
            case_store.close()

            if case:
                preconditions = getattr(case, "preconditions", "") or ""
                expected = getattr(case, "expected_result", "") or ""

                if preconditions:
                    lines.append(f"**前置条件**: {preconditions[:300]}")
                if expected:
                    lines.append(f"**预期结果**: {expected[:300]}")

                # Format test steps from TestStep objects
                steps_json = getattr(case, "test_steps", "[]") or "[]"
                if steps_json and steps_json != "[]":
                    try:
                        steps = _json.loads(steps_json)
                        if steps:
                            step_lines = []
                            for s in steps[:8]:  # Max 8 steps in card
                                step_num = s.get("step", s.get("index", "?"))
                                action = s.get("action", "") or s.get("description", "")
                                step_lines.append(f"  {step_num}. {action[:100]}")
                            if len(steps) > 8:
                                step_lines.append(f"  ... (共 {len(steps)} 步)")
                            lines.append("**测试步骤**:\n" + "\n".join(step_lines))
                    except (ValueError, TypeError, _json.JSONDecodeError):
                        pass
        except Exception:
            pass

    # Fetch execution result (actual test result)
    if exec_id:
        try:
            from src.storage.execution_store import ExecutionStore
            exec_store = ExecutionStore(db_path)
            exec_record = exec_store.get(exec_id)
            exec_store.close()

            if exec_record:
                fail_reason = exec_record.get("fail_reason", "")
                exec_result = exec_record.get("exec_result", "")
                if fail_reason:
                    lines.append(f"**测试结果**: {fail_reason[:300]}")
                elif exec_result:
                    lines.append(f"**测试结果**: {exec_result[:300]}")
        except Exception:
            pass

    return lines


def _feishu_notify_card(title: str, content_lines: list[str], bug_id: str,
                        actions: list[dict] | None = None) -> str | None:
    """Send a Feishu card notification — app-first, webhook fallback.

    Returns message_id on success, None if both channels fail.
    """
    elements: list[dict] = [
        {"tag": "markdown", "content": "\n".join(content_lines)},
    ]
    if actions:
        elements.append({"tag": "action", "actions": actions})
    elements.append({"tag": "hr"})
    elements.append({
        "tag": "note",
        "elements": [{
            "tag": "plain_text",
            "content": f"智能体自动化测试平台 | {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M')}",
        }],
    })

    card = {
        "header": {
            "title": {"tag": "plain_text", "content": title},
            "template": "blue",
        },
        "elements": elements,
    }

    # Channel 1: Feishu App (preferred)
    from src.integrations.feishu_app_client import FeishuAppClient
    app = FeishuAppClient()
    if app.is_configured and _os.getenv("FEISHU_CHAT_ID"):
        msg_id = app.send_card_to_chat(card)
        if msg_id:
            logger.info(f"[DefectLoop] App 通知已发送: {bug_id}")
            return msg_id

    # Channel 2: Webhook fallback
    from src.integrations.feishu_client import FeishuNotifier
    notifier = FeishuNotifier()
    if notifier.is_configured:
        msg_id = notifier.send_card(card)
        if msg_id:
            logger.info(f"[DefectLoop] Webhook 通知已发送: {bug_id}")
            return msg_id

    return None


class DefectLoopEngine:
    """Orchestrates the full defect lifecycle from failure to closure.

    Usage:
        engine = DefectLoopEngine()
        engine.handle_failure(exec_result_dict, case)
        engine.handle_fix("BUG-20260522-0001")
    """

    def __init__(self, db_path: str = "data/platform.db"):
        self._db_path = db_path

    # —— Handle Failure ——————————————————————————————————————

    def handle_failure(
        self,
        case_id: str,
        exec_id: str,
        fail_reason: str = "",
        module_path: str = "",
        priority: str = "P2",
    ) -> dict | None:
        """Handle a test execution failure.

        1. Run diagnostic agent to determine root cause
        2. If it's a product bug → create defect → push to TAPD → notify Feishu
        3. If not a bug → just log the diagnosis

        Args:
            case_id: The case that failed.
            exec_id: Execution record ID.
            fail_reason: Failure description.
            module_path: Module path for the defect.
            priority: Case priority.

        Returns:
            Defect dict if one was created, None otherwise.
        """
        # Step 1: Diagnose
        diagnosis = self._run_diagnosis(exec_id)
        if diagnosis is None:
            logger.info(
                f"[DefectLoop] {exec_id}: diagnosis skipped (no data or agent unavailable)"
            )
            return None

        is_bug = getattr(diagnosis, "is_bug", False)
        should_create = getattr(diagnosis, "should_create_defect", False)
        root_cause = getattr(diagnosis, "root_cause", "未知")
        suggestion = getattr(diagnosis, "suggestion", "")

        logger.info(
            f"[DefectLoop] {exec_id}: is_bug={is_bug}, "
            f"should_create={should_create}, root_cause={root_cause}"
        )

        if not is_bug:
            # Not a product defect — environmental or test issue
            logger.info(
                f"[DefectLoop] {exec_id}: not a bug ({root_cause}), no defect created"
            )
            return None

        # Step 2: Create defect
        defect = self._create_defect(
            case_id=case_id,
            exec_id=exec_id,
            fail_reason=fail_reason,
            module_path=module_path,
            priority=priority,
            diagnosis=diagnosis,
        )

        if defect is None:
            return None

        bug_id = defect.get("bug_id", "")

        # Step 3: Push to TAPD
        self._push_to_tapd(bug_id)

        # Step 4: Notify via Feishu
        self._notify_bug_created(defect)

        return defect

    def handle_failure_simple(
        self,
        case_id: str,
        exec_id: str,
        case_title: str = "",
        fail_reason: str = "",
        module_path: str = "",
        priority: str = "P2",
    ) -> dict | None:
        """Handle a failure by directly creating a defect (skip diagnosis).

        Use this when diagnosis is not available or the failure is clearly a bug.
        """

        # Create defect
        try:
            from src.storage.defect_store import DefectStore

            defect_store = DefectStore(self._db_path)
            bug_id = defect_store.insert(
                bug_title=f"[自动] {case_id} 执行失败: {case_title[:60]}",
                severity="一般",
                priority=priority,
                description=(
                    f"执行ID: {exec_id}\n"
                    f"失败原因: {fail_reason[:500]}\n"
                    f"根因: 未诊断（快速模式）"
                ),
                case_id=case_id,
                exec_id=exec_id,
                module_path=module_path,
            )
            defect_store.close()
        except Exception as e:
            logger.warning(f"[DefectLoop] Failed to create defect: {e}")
            return None

        if not bug_id:
            return None

        # Push to TAPD
        self._push_to_tapd(bug_id)

        # Notify
        notif_cfg = get_notification_config()
        if notif_cfg.get("on_bug_created", False):
            detail_lines = _build_case_detail_lines(case_id, exec_id, self._db_path)
            msg_id = _feishu_notify_card(
                title=f"📌 新缺陷: {case_title[:60]}",
                content_lines=[
                    f"📌 **新缺陷已创建**",
                    f"",
                    f"**编号**: {bug_id}",
                    f"**标题**: {case_title[:100]}",
                    f"**严重程度**: 一般",
                    *(["", "---", ""] if detail_lines else []),
                    *detail_lines,
                ],
                bug_id=bug_id,
                actions=[
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "✅ 已修复"},
                        "type": "primary",
                        "value": _json.dumps({"action": "accept", "bug_id": bug_id}),
                    },
                ],
            )
            if msg_id:
                try:
                    from src.storage.defect_store import DefectStore
                    dstore = DefectStore(self._db_path)
                    dstore.update_feishu_msg_id(bug_id, msg_id)
                    dstore.close()
                except Exception:
                    pass
        else:
            logger.debug(f"[DefectLoop] 通知已关闭(on_bug_created=false)，跳过: {bug_id}")

        logger.info(f"[DefectLoop] Created defect {bug_id} (simple mode)")
        return {"bug_id": bug_id, "case_id": case_id, "exec_id": exec_id}

    # —— Handle Fix ——————————————————————————————————————————

    def handle_fix(self, bug_id: str) -> dict:
        """Handle a defect that has been marked as fixed.

        1. Run acceptance agent to verify the fix
        2. If accepted → close defect → notify
        3. If rejected → reopen defect → notify

        Args:
            bug_id: Defect ID to verify.

        Returns:
            Dict with acceptance summary.
        """
        from src.agents.acceptance import AcceptanceAgent

        agent = AcceptanceAgent(db_path=self._db_path, headless=True)
        result = agent.accept(bug_id)

        # Notify based on outcome
        self._notify_acceptance_result(bug_id, result)

        logger.info(
            f"[DefectLoop] {bug_id}: acceptance → {result.action_taken} "
            f"(accepted={result.accepted})"
        )

        return {
            "bug_id": bug_id,
            "accepted": result.accepted,
            "action_taken": result.action_taken,
            "note": result.note,
            "rerun_count": len(result.rerun_results),
        }

    # —— Internal ————————————————————————————————————————————

    def _run_diagnosis(self, exec_id: str):
        """Run DiagnosticAgent on an execution record. Returns DiagnosisResult or None."""
        try:
            from src.agents.diagnostic import DiagnosticAgent

            agent = DiagnosticAgent()
            return agent.diagnose(exec_id)
        except Exception as e:
            logger.warning(f"[DefectLoop] Diagnosis failed for {exec_id}: {e}")
            return None

    def _create_defect(
        self,
        case_id: str,
        exec_id: str,
        fail_reason: str,
        module_path: str,
        priority: str,
        diagnosis,
    ) -> dict | None:
        """Create a defect in DefectStore. Returns defect dict or None."""
        try:
            from src.storage.defect_store import DefectStore

            root_cause = getattr(diagnosis, "root_cause", "未知")
            suggestion = getattr(diagnosis, "suggestion", "")
            title_prefix = f"[{root_cause}]"

            store = DefectStore(self._db_path)
            bug_id = store.insert(
                bug_title=(
                    f"{title_prefix} {case_id} 执行失败: {fail_reason[:60]}"
                ),
                severity="一般",
                priority=priority,
                description=(
                    f"执行ID: {exec_id}\n"
                    f"失败原因: {fail_reason[:500]}\n"
                    f"根因分析: {root_cause}\n"
                    f"修复建议: {suggestion[:500]}"
                ),
                case_id=case_id,
                exec_id=exec_id,
                module_path=module_path,
            )

            # Link execution record to defect
            if bug_id:
                from src.storage.execution_store import ExecutionStore
                exec_store = ExecutionStore(self._db_path)
                exec_store.link_bug(exec_id, bug_id)
                exec_store.close()

            store.close()
            if bug_id:
                logger.info(f"[DefectLoop] Created defect {bug_id}")
                return {
                    "bug_id": bug_id,
                    "case_id": case_id,
                    "exec_id": exec_id,
                    "root_cause": root_cause,
                    "suggestion": suggestion,
                }
        except Exception as e:
            logger.warning(f"[DefectLoop] Defect creation failed: {e}")

        return None

    def _push_to_tapd(self, bug_id: str) -> None:
        """Push a defect to TAPD (no-op if unconfigured)."""
        try:
            from src.integrations.tapd_sync import TapdSyncService

            service = TapdSyncService(db_path=self._db_path)
            tapd_id = service.push_to_tapd(bug_id)
            if tapd_id:
                logger.info(f"[DefectLoop] Pushed {bug_id} → TAPD {tapd_id}")
            service.close()
        except Exception as e:
            logger.warning(f"[DefectLoop] TAPD push failed for {bug_id}: {e}")

    def _notify_bug_created(self, defect: dict) -> None:
        """Send Feishu notification (with action buttons) for new defect."""
        notif_cfg = get_notification_config()
        if not notif_cfg.get("on_bug_created", False):
            logger.debug(f"[DefectLoop] 通知已关闭(on_bug_created=false)，跳过: {defect.get('bug_id', '')}")
            return
        try:
            bug_id = defect.get("bug_id", "")
            case_id = defect.get("case_id", "")
            exec_id = defect.get("exec_id", "")
            detail_lines = _build_case_detail_lines(case_id, exec_id, self._db_path)
            msg_id = _feishu_notify_card(
                title=f"📌 新缺陷: {case_id[:60]}",
                content_lines=[
                    f"📌 **新缺陷已创建**",
                    f"",
                    f"**编号**: {bug_id}",
                    f"**标题**: {case_id[:100]}",
                    f"**严重程度**: 一般",
                    *(["", "---", ""] if detail_lines else []),
                    *detail_lines,
                ],
                bug_id=bug_id,
                actions=[
                    {
                        "tag": "button",
                        "text": {"tag": "plain_text", "content": "✅ 已修复"},
                        "type": "primary",
                        "value": _json.dumps({"action": "accept", "bug_id": bug_id}),
                    },
                ],
            )
            if msg_id:
                try:
                    from src.storage.defect_store import DefectStore
                    store = DefectStore(self._db_path)
                    store.update_feishu_msg_id(bug_id, msg_id)
                    store.close()
                except Exception:
                    pass
        except Exception as e:
            logger.warning(f"[DefectLoop] Feishu notify failed: {e}")

    def _notify_acceptance_result(
        self, bug_id: str, result
    ) -> None:
        """Send Feishu notification for acceptance result."""
        notif_cfg = get_notification_config()
        if not notif_cfg.get("on_bug_resolved", False):
            logger.debug(f"[DefectLoop] 通知已关闭(on_bug_resolved=false)，跳过: {bug_id}")
            return
        try:
            # Fetch case_id/exec_id for test detail lines
            case_id = ""
            exec_id = ""
            try:
                from src.storage.defect_store import DefectStore
                dstore = DefectStore(self._db_path)
                defect = dstore.get(bug_id)
                if defect:
                    case_id = defect.get("case_id", "")
                    exec_id = defect.get("exec_id", "")
                dstore.close()
            except Exception:
                pass

            detail_lines = _build_case_detail_lines(case_id, exec_id, self._db_path)

            if result.accepted:
                _feishu_notify_card(
                    title=f"✅ 缺陷已修复: {bug_id}",
                    content_lines=[
                        f"**编号**: {bug_id}",
                        f"**状态**: 已修复，等待验收",
                    ],
                    bug_id=bug_id,
                )
            else:
                _feishu_notify_card(
                    title=f"❌ 验收失败: {bug_id}",
                    content_lines=[
                        f"**编号**: {bug_id}",
                        f"**原因**: {result.note[:200]}",
                        f"**状态**: 已重新打开，请重新修复",
                        *(["", "---", ""] if detail_lines else []),
                        *detail_lines,
                    ],
                    bug_id=bug_id,
                    actions=[
                        {
                            "tag": "button",
                            "text": {"tag": "plain_text", "content": "✅ 已修复"},
                            "type": "primary",
                            "value": _json.dumps({"action": "accept", "bug_id": bug_id}),
                        },
                    ],
                )
        except Exception as e:
            logger.warning(f"[DefectLoop] Feishu notify failed: {e}")
