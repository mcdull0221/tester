"""Unit tests for ExecutionStore and DefectStore."""
import pytest
from datetime import datetime, timezone

from src.storage.execution_store import ExecutionStore
from src.storage.defect_store import DefectStore
from src.storage.case_model import TestCase, TestStep, StepResult, ExecutionResult


# ── ExecutionStore ──────────────────────────────────────────

class TestExecutionStore:
    """Execution record storage tests."""

    def test_insert_from_result_stores_record(self, temp_db):
        store = ExecutionStore(temp_db)
        result = ExecutionResult(
            case_id="TC-20260521-0001",
            result="通过",
            step_results=[
                StepResult(step=1, result="通过", duration_ms=1500),
                StepResult(step=2, result="通过", duration_ms=800),
            ],
            fail_reason="",
            duration_ms=3000,
            self_heal_events=0,
        )
        exec_id = store.insert_from_result(
            result,
            exec_env="Chromium-headless/1920x1080",
            exec_by="cli",
            session_id="SESSION-20260521-test",
        )

        assert exec_id.startswith("EXEC-")
        assert len(exec_id) == 18  # EXEC-YYYYMMDD-NNNN = 18 chars

        record = store.get(exec_id)
        assert record is not None
        assert record["case_id"] == "TC-20260521-0001"
        assert record["exec_result"] == "通过"
        assert record["exec_env"] == "Chromium-headless/1920x1080"
        store.close()

    def test_insert_from_result_failure(self, temp_db):
        store = ExecutionStore(temp_db)
        result = ExecutionResult(
            case_id="TC-20260521-0002",
            result="失败",
            step_results=[
                StepResult(step=1, result="通过", duration_ms=500),
                StepResult(step=2, result="失败", error="元素未找到: 提交按钮", duration_ms=3000),
            ],
            fail_reason="步骤2: 元素未找到: 提交按钮",
            duration_ms=5000,
            self_heal_events=1,
        )
        exec_id = store.insert_from_result(result, exec_env="test", exec_by="test",
                                           session_id="SESS-TEST")
        record = store.get(exec_id)
        assert record["exec_result"] == "失败"
        assert "元素未找到" in record["fail_reason"]
        store.close()

    def test_step_results_serialized(self, temp_db):
        store = ExecutionStore(temp_db)
        result = ExecutionResult(
            case_id="TC-TEST",
            result="通过",
            step_results=[
                StepResult(step=1, result="通过", duration_ms=100,
                          error=""),
                StepResult(step=2, result="通过", duration_ms=200,
                          error=""),
                StepResult(step=3, result="通过", duration_ms=300,
                          error=""),
            ],
            fail_reason="",
            duration_ms=600,
            self_heal_events=0,
        )
        exec_id = store.insert_from_result(result, exec_env="test", exec_by="test",
                                           session_id="SESS-TEST")
        record = store.get(exec_id)

        # step_results is already parsed by ExecutionStore.get()
        steps = record["step_results"]
        assert len(steps) == 3
        assert steps[0]["step"] == 1
        assert steps[0]["result"] == "通过"
        store.close()

    def test_get_by_case_returns_list(self, temp_db):
        store = ExecutionStore(temp_db)
        for i in range(3):
            result = ExecutionResult(
                case_id="TC-REPEAT",
                result="通过" if i < 2 else "失败",
                step_results=[],
                fail_reason="" if i < 2 else "test failure",
                duration_ms=100 * (i + 1),
                self_heal_events=i,
            )
            store.insert_from_result(result, exec_env="test", exec_by="test",
                                     session_id=f"SESS-{i}")

        records = store.get_by_case("TC-REPEAT")
        assert len(records) == 3
        store.close()

    def test_get_by_session(self, temp_db):
        store = ExecutionStore(temp_db)
        session_id = "SESSION-SPECIFIC"
        for i in range(2):
            result = ExecutionResult(
                case_id=f"TC-CASE-{i}",
                result="通过",
                step_results=[],
                fail_reason="",
                duration_ms=100,
                self_heal_events=0,
            )
            store.insert_from_result(result, exec_env="test", exec_by="test",
                                     session_id=session_id)

        # Add one with different session
        other_result = ExecutionResult(
            case_id="TC-OTHER", result="通过", step_results=[],
            fail_reason="", duration_ms=100, self_heal_events=0,
        )
        store.insert_from_result(other_result, exec_env="test", exec_by="test",
                                 session_id="OTHER-SESSION")

        records = store.get_by_session(session_id)
        assert len(records) == 2
        store.close()

    def test_list_recent_with_limit(self, temp_db):
        store = ExecutionStore(temp_db)
        for i in range(5):
            result = ExecutionResult(
                case_id=f"TC-RECENT-{i}",
                result="通过",
                step_results=[],
                fail_reason="",
                duration_ms=100,
                self_heal_events=0,
            )
            store.insert_from_result(result, exec_env="test", exec_by="test",
                                     session_id="SESS-RECENT")

        records = store.list_recent(limit=3)
        assert len(records) == 3
        store.close()

    def test_get_statistics_calculates_pass_rate(self, temp_db):
        store = ExecutionStore(temp_db)
        # Insert 3 pass, 1 fail
        for i in range(3):
            result = ExecutionResult(
                case_id=f"TC-STAT-{i}",
                result="通过",
                step_results=[],
                fail_reason="",
                duration_ms=100,
                self_heal_events=0,
            )
            store.insert_from_result(result, exec_env="test", exec_by="test",
                                     session_id="SESS-STAT")

        fail_result = ExecutionResult(
            case_id="TC-STAT-FAIL",
            result="失败",
            step_results=[],
            fail_reason="test failure",
            duration_ms=100,
            self_heal_events=0,
        )
        store.insert_from_result(fail_result, exec_env="test", exec_by="test",
                                 session_id="SESS-STAT")

        stats = store.get_statistics(days=30)
        assert stats["total"] == 4
        assert stats["pass_rate"] == 75.0
        store.close()

    def test_link_bug(self, temp_db):
        store = ExecutionStore(temp_db)
        result = ExecutionResult(
            case_id="TC-LINK",
            result="失败",
            step_results=[],
            fail_reason="failed",
            duration_ms=100,
            self_heal_events=0,
        )
        exec_id = store.insert_from_result(result, exec_env="test", exec_by="test",
                                           session_id="SESS-LINK")

        store.link_bug(exec_id, "BUG-20260521-0001")
        record = store.get(exec_id)
        assert record["bug_id"] == "BUG-20260521-0001"
        store.close()

    def test_get_nonexistent(self, temp_db):
        store = ExecutionStore(temp_db)
        result = store.get("EXEC-99999999-9999")
        assert result is None
        store.close()


# ── DefectStore ─────────────────────────────────────────────

class TestDefectStore:
    """Defect record storage tests."""

    def test_insert_and_get(self, temp_db):
        store = DefectStore(temp_db)
        bug_id = store.insert(
            bug_title="登录页密码输入框placeholder缺失",
            severity="一般",
            priority="P2",
            description="密码输入框缺少placeholder属性，用户无法理解输入要求",
            case_id="TC-TEST-001",
            exec_id="EXEC-TEST-001",
            module_path="智能体自动化测试平台/登录模块/账号密码登录",
        )

        assert bug_id.startswith("BUG-")
        assert len(bug_id) == 17  # BUG-YYYYMMDD-NNNN = 17 chars

        bug = store.get(bug_id)
        assert bug is not None
        assert bug["bug_title"] == "登录页密码输入框placeholder缺失"
        assert bug["severity"] == "一般"
        assert bug["status"] == "新建"
        assert bug["case_id"] == "TC-TEST-001"
        store.close()

    def test_status_transitions_valid(self, temp_db):
        store = DefectStore(temp_db)
        bug_id = store.insert(
            bug_title="测试状态流转",
            severity="一般",
            priority="P2",
            description="测试",
        )

        # Valid transitions
        store.update_status(bug_id, "已确认")
        bug = store.get(bug_id)
        assert bug["status"] == "已确认"

        store.update_status(bug_id, "修复中")
        bug = store.get(bug_id)
        assert bug["status"] == "修复中"

        store.update_status(bug_id, "已修复")
        bug = store.get(bug_id)
        assert bug["status"] == "已修复"

        store.update_status(bug_id, "待验收")
        bug = store.get(bug_id)
        assert bug["status"] == "待验收"

        store.update_status(bug_id, "已关闭")
        bug = store.get(bug_id)
        assert bug["status"] == "已关闭"
        store.close()

    def test_status_transition_invalid(self, temp_db):
        store = DefectStore(temp_db)
        bug_id = store.insert(
            bug_title="测试非法流转",
            severity="一般",
            priority="P2",
            description="测试",
        )

        # Cannot go from "新建" directly to "已修复"
        with pytest.raises(ValueError, match="无效状态转换"):
            store.update_status(bug_id, "已修复")

        # Cannot set to invalid status name
        with pytest.raises(ValueError, match="无效状态转换"):
            store.update_status(bug_id, "不存在的状态")

        store.close()

    def test_get_by_case(self, temp_db):
        store = DefectStore(temp_db)
        for i in range(2):
            store.insert(
                bug_title=f"用例A缺陷{i}",
                severity="一般",
                priority="P2",
                description=f"测试{i}",
                case_id="TC-SHARED-CASE",
            )
        store.insert(
            bug_title="用例B缺陷",
            severity="一般",
            priority="P2",
            description="测试",
            case_id="TC-OTHER-CASE",
        )

        bugs_a = store.get_by_case("TC-SHARED-CASE")
        bugs_b = store.get_by_case("TC-OTHER-CASE")

        assert len(bugs_a) == 2
        assert len(bugs_b) == 1
        store.close()

    def test_get_by_exec(self, temp_db):
        store = DefectStore(temp_db)
        store.insert(
            bug_title="执行关联缺陷",
            severity="严重",
            priority="P0",
            description="测试",
            exec_id="EXEC-20260521-0001",
        )

        bugs = store.get_by_exec("EXEC-20260521-0001")
        assert len(bugs) == 1
        assert bugs[0]["severity"] == "严重"
        store.close()

    def test_list_open_returns_only_open(self, temp_db):
        store = DefectStore(temp_db)
        b1 = store.insert(bug_title="未关闭1", severity="一般", priority="P2",
                          description="测试")
        b2 = store.insert(bug_title="未关闭2", severity="一般", priority="P2",
                          description="测试")
        b3 = store.insert(bug_title="已关闭", severity="一般", priority="P2",
                          description="测试")

        store.update_status(b3, "已确认")
        store.update_status(b3, "修复中")
        store.update_status(b3, "已修复")
        store.update_status(b3, "待验收")
        store.update_status(b3, "已关闭")

        open_bugs = store.list_open()
        assert len(open_bugs) == 2
        store.close()

    def test_assign(self, temp_db):
        store = DefectStore(temp_db)
        bug_id = store.insert(
            bug_title="分配测试",
            severity="一般",
            priority="P2",
            description="测试",
        )

        store.assign(bug_id, "developer1")
        bug = store.get(bug_id)
        assert bug["assigned_to"] == "developer1"
        store.close()

    def test_list_by_status(self, temp_db):
        store = DefectStore(temp_db)
        b1 = store.insert(bug_title="新建缺陷", severity="一般", priority="P2",
                          description="测试")
        b2 = store.insert(bug_title="确认缺陷", severity="一般", priority="P2",
                          description="测试")
        store.update_status(b2, "已确认")

        new_bugs = store.list_by_status("新建")
        confirmed_bugs = store.list_by_status("已确认")

        assert len(new_bugs) == 1
        assert len(confirmed_bugs) == 1
        store.close()

    def test_count_open(self, temp_db):
        store = DefectStore(temp_db)
        assert store.count_open() == 0

        for i in range(3):
            store.insert(bug_title=f"缺陷{i}", severity="一般", priority="P2",
                        description="测试")

        assert store.count_open() == 3

        # Close one
        bug = store.insert(bug_title="要关闭的", severity="一般", priority="P2",
                          description="测试")
        store.update_status(bug, "已确认")
        store.update_status(bug, "修复中")
        store.update_status(bug, "已修复")
        store.update_status(bug, "待验收")
        store.update_status(bug, "已关闭")

        assert store.count_open() == 3
        store.close()

    def test_get_nonexistent(self, temp_db):
        store = DefectStore(temp_db)
        result = store.get("BUG-99999999-9999")
        assert result is None
        store.close()
