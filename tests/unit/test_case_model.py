"""Unit tests for TestCase, TestStep, StepResult, and ExecutionResult models."""
import json
import pytest
from datetime import datetime, timezone

from src.storage.case_model import TestCase, TestStep, StepResult, ExecutionResult


class TestTestStep:
    """TestStep dataclass tests."""

    def test_creation_with_defaults(self):
        step = TestStep(step=1, action="点击按钮", expected="按钮被点击")
        assert step.step == 1
        assert step.action == "点击按钮"
        assert step.data == ""
        assert step.expected == "按钮被点击"
        assert step.selector_hint == ""

    def test_creation_full(self):
        step = TestStep(
            step=5,
            action="输入用户名",
            data="admin",
            expected="用户名已填入",
            selector_hint="用户名输入框",
        )
        assert step.step == 5
        assert step.data == "admin"
        assert step.selector_hint == "用户名输入框"


class TestStepResult:
    """StepResult dataclass tests."""

    def test_creation_pass(self):
        sr = StepResult(step=1, result="通过", duration_ms=500)
        assert sr.step == 1
        assert sr.result == "通过"
        assert sr.error == ""

    def test_creation_fail(self):
        sr = StepResult(step=2, result="失败", error="元素未找到", duration_ms=3000)
        assert sr.result == "失败"
        assert sr.error == "元素未找到"


class TestExecutionResult:
    """ExecutionResult dataclass tests."""

    def test_creation_pass(self):
        result = ExecutionResult(
            case_id="TC-001",
            result="通过",
            step_results=[StepResult(step=1, result="通过", duration_ms=100)],
            fail_reason="",
            duration_ms=500,
            self_heal_events=0,
        )
        assert result.case_id == "TC-001"
        assert result.result == "通过"
        assert len(result.step_results) == 1

    def test_creation_fail_with_heal(self):
        result = ExecutionResult(
            case_id="TC-002",
            result="失败",
            step_results=[
                StepResult(step=1, result="通过", duration_ms=100),
                StepResult(step=2, result="失败", error="断言失败", duration_ms=200),
            ],
            fail_reason="步骤2: 断言失败",
            duration_ms=1000,
            self_heal_events=2,
        )
        assert result.result == "失败"
        assert result.self_heal_events == 2


class TestTestCaseModel:
    """TestCase dataclass tests."""

    def test_minimal_creation(self):
        case = TestCase(
            sub_function="测试功能",
            test_item="测试项",
            priority="P2",
            preconditions="无",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="结果",
        )
        assert case.case_id == ""  # Auto-generated on insert
        assert case.sub_function == "测试功能"
        assert case.status == "启用"
        assert case.priority == "P2"
        assert case.review_status == "待评审"  # Default

    def test_full_creation(self):
        case = TestCase(
            case_id="TC-CUSTOM-001",
            sub_function="完整测试",
            test_item="全字段测试项",
            priority="P0",
            preconditions="前置条件1\n前置条件2",
            test_steps=[
                TestStep(step=1, action="步骤1", data="数据1", expected="预期1"),
                TestStep(step=2, action="步骤2", data="数据2", expected="预期2"),
            ],
            expected_result="预期最终结果",
            actual_result="实际结果",
            module_path="智能体自动化测试平台/模块A/子模块B",
            case_type="接口测试",
            tags="标签1,标签2",
            status="禁用",
            source_type="手工录入",
            source_file="test.xlsx",
            review_status="已评审",
            reviewed_by="评审人A",
            review_comment="评审通过",
            version="v2.0",
            remark="备注信息",
            exec_method="api",
            requirement_id="REQ-001",
            exec_count=5,
            pass_count=4,
            fail_count=1,
        )
        assert case.case_id == "TC-CUSTOM-001"
        assert case.exec_count == 5
        assert case.pass_count == 4
        assert case.fail_count == 1
        assert case.version == "v2.0"
        assert case.tags == "标签1,标签2"

    def test_to_dict_roundtrip(self):
        case = TestCase(
            case_id="TC-RT-001",
            sub_function="往返测试",
            test_item="序列化往返",
            priority="P1",
            preconditions="前置",
            test_steps=[
                TestStep(step=1, action="动作1", data="数据1", expected="预期1",
                        selector_hint="hint1"),
                TestStep(step=2, action="动作2", data="数据2", expected="预期2",
                        selector_hint="hint2"),
            ],
            expected_result="最终预期",
            actual_result="最终实际",
            module_path="模块路径",
            tags="tag1,tag2",
            status="启用",
            source_type="手工录入",
            review_status="待评审",
            version="v1.0",
            exec_count=10,
            pass_count=8,
            fail_count=2,
            remark="备注",
        )

        d = case.to_dict()
        restored = TestCase.from_dict(d)

        assert restored.case_id == case.case_id
        assert restored.sub_function == case.sub_function
        assert restored.test_item == case.test_item
        assert restored.priority == case.priority
        assert restored.status == case.status
        assert len(restored.test_steps) == 2
        assert restored.test_steps[0].step == 1
        assert restored.test_steps[0].action == "动作1"
        assert restored.test_steps[0].selector_hint == "hint1"
        assert restored.test_steps[1].step == 2
        assert restored.test_steps[1].action == "动作2"
        assert restored.tags == "tag1,tag2"
        assert restored.exec_count == 10
        assert restored.pass_count == 8
        assert restored.fail_count == 2

    def test_from_dict_minimal(self):
        d = {
            "sub_function": "最小",
            "test_item": "最小测试",
            "priority": "P3",
            "preconditions": "",
            "test_steps": json.dumps([{"step": 1, "action": "do"}]),
            "expected_result": "",
        }
        case = TestCase.from_dict(d)
        assert case.sub_function == "最小"
        assert case.case_id == ""
        assert case.status == "启用"
        assert len(case.test_steps) == 1
        assert case.test_steps[0].action == "do"

    def test_steps_json_serialization(self):
        """Verify steps are serialized to JSON string in to_dict (how they're stored in DB)."""
        case = TestCase(
            sub_function="JSON测试",
            test_item="步骤序列化",
            priority="P2",
            preconditions="",
            test_steps=[
                TestStep(step=1, action="打开页面", data="http://example.com",
                        expected="页面显示", selector_hint="URL"),
                TestStep(step=2, action="输入文本", data="hello",
                        expected="文本显示", selector_hint="输入框"),
            ],
            expected_result="完成",
        )

        d = case.to_dict()
        # test_steps is a JSON string in to_dict
        assert isinstance(d["test_steps"], str)
        parsed = json.loads(d["test_steps"])
        assert len(parsed) == 2
        assert parsed[0]["action"] == "打开页面"

    def test_empty_steps(self):
        case = TestCase(
            sub_function="空步骤",
            test_item="无步骤测试",
            priority="P3",
            preconditions="",
            test_steps=[],
            expected_result="",
        )
        d = case.to_dict()
        # Empty steps serialized as "[]"
        assert d["test_steps"] == "[]"
        parsed = json.loads(d["test_steps"])
        assert parsed == []

    def test_default_values(self):
        case = TestCase(
            sub_function="默认值",
            test_item="默认值测试",
            priority="P2",
            preconditions="",
            test_steps=[TestStep(step=1, action="操作")],
            expected_result="",
        )
        assert case.case_id == ""
        assert case.status == "启用"
        assert case.case_type == "功能测试"
        assert case.review_status == "待评审"
        assert case.source_type == "手工录入"
        assert case.exec_method == "自动"
        assert case.version == "v1.0"
        assert case.exec_count == 0
        assert case.pass_count == 0
        assert case.fail_count == 0
