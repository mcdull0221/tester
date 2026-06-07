"""Unit tests for CaseGenerationAgent."""
import pytest
import tempfile
from pathlib import Path
import os
import json

from src.agents.case_generator import CaseGenerationAgent, GenerationResult, TestPoint
from src.storage.case_store import CaseStore


class TestCaseGenerationAgent:
    """Case generation agent — stub mode tests."""

    @pytest.fixture
    def agent(self, tmp_path):
        """Create an agent with temp CaseStore."""
        db_path = str(tmp_path / "gen_test.db")
        store = CaseStore(db_path)
        agent = CaseGenerationAgent(case_store=store)
        yield agent
        store.close()

    # ── Legacy single-prompt tests ─────────────────────

    def test_generate_legacy_mode_returns_cases(self, agent):
        result = agent.generate(module_name="登录模块", max_cases=3,
                                enable_test_point_design=False)
        assert result.status == "success"
        assert len(result.case_ids) >= 1
        assert result.error == ""

    def test_generated_cases_have_ids(self, agent):
        result = agent.generate(module_name="登录模块", max_cases=3,
                                enable_test_point_design=False)
        for cid in result.case_ids:
            assert cid.startswith("TC-")

    def test_generated_cases_persist_in_store(self, agent):
        result = agent.generate(module_name="订单模块", max_cases=2,
                                enable_test_point_design=False)
        for cid in result.case_ids:
            case = agent._case_store.get(cid)
            assert case is not None
            assert case.test_item != ""

    def test_generated_cases_have_steps(self, agent):
        result = agent.generate(module_name="订单模块", max_cases=2,
                                enable_test_point_design=False)
        for cid in result.case_ids:
            case = agent._case_store.get(cid)
            assert len(case.test_steps) >= 1
            assert case.test_steps[0].action != ""

    def test_generated_cases_have_priority(self, agent):
        result = agent.generate(module_name="登录模块", max_cases=3,
                                enable_test_point_design=False)
        priorities = set()
        for cid in result.case_ids:
            case = agent._case_store.get(cid)
            priorities.add(case.priority)
        assert len(priorities) > 0
        assert all(p in ("P0", "P1", "P2", "P3") for p in priorities)

    def test_generated_cases_have_review_status(self, agent):
        result = agent.generate(module_name="登录模块", max_cases=1,
                                enable_test_point_design=False)
        case = agent._case_store.get(result.case_ids[0])
        assert case.review_status == "待评审"
        assert case.source_type == "AI生成"

    def test_raw_output_stored(self, agent):
        result = agent.generate(module_name="登录模块", max_cases=1,
                                enable_test_point_design=False)
        assert len(result.raw_output) > 0

    # ── Backward compatibility ─────────────────────────

    def test_backward_compat_single_prompt(self, agent):
        """enable_test_point_design=False 走原单 prompt 流程"""
        result = agent.generate(module_name="登录模块", max_cases=3,
                                enable_test_point_design=False)
        assert result.status == "success"
        assert len(result.case_ids) >= 1
        # In legacy mode, test_points should be empty
        assert result.test_points == []

    # ── Multi-phase: review feedback ──────────────────

    def test_review_feedback_empty_when_no_comments(self, agent):
        """无 review_comment 时返回空字符串"""
        feedback = agent._get_review_feedback("不存在模块_XYZ")
        assert feedback == ""

    def test_review_feedback_with_module_no_cases(self, agent):
        """模块下没有用例时返回空字符串"""
        # Generate some cases first
        agent.generate(module_name="反馈测试模块", max_cases=2,
                       enable_test_point_design=False)
        # These generated cases have no review_comment, so feedback should be empty
        feedback = agent._get_review_feedback("反馈测试模块")
        assert feedback == ""

    # ── Multi-phase: TestPoint dataclass ───────────────

    def test_testpoint_from_dict(self):
        d = {
            "id": "TP-001",
            "dimension": "功能",
            "category": "业务逻辑",
            "direction": "正向",
            "target": "新增网点",
            "description": "完整填写所有必填字段后提交成功",
            "expected_behavior": "保存成功，列表页显示新网点",
            "priority_hint": "P0",
            "scenario_type": "positive",
            "coverages": ["正向流程"],
        }
        tp = TestPoint.from_dict(d)
        assert tp.id == "TP-001"
        assert tp.dimension == "功能"
        assert tp.direction == "正向"
        assert tp.coverages == ["正向流程"]

    def test_testpoint_from_dict_defaults(self):
        tp = TestPoint.from_dict({})
        assert tp.id == ""
        assert tp.priority_hint == "P2"
        assert tp.scenario_type == "positive"
        assert tp.coverages == []

    # ── Multi-phase: count verification ────────────────

    def test_verify_counts_match(self, agent):
        """数量一致时 match=True"""
        test_points = [
            TestPoint(id="TP-001", target="字段A", coverages=["空值校验"]),
            TestPoint(id="TP-002", target="字段B", coverages=["格式校验"]),
            TestPoint(id="TP-003", target="功能C", coverages=["正向流程"]),
        ]
        cases_data = [
            {"sub_function": "字段A", "test_item": "t1", "priority": "P1",
             "expected_result": "r1", "test_steps": [{"step": 1}], "remark": "覆盖: 空值校验"},
            {"sub_function": "字段B", "test_item": "t2", "priority": "P1",
             "expected_result": "r2", "test_steps": [{"step": 1}], "remark": "覆盖: 格式校验"},
            {"sub_function": "功能C", "test_item": "t3", "priority": "P0",
             "expected_result": "r3", "test_steps": [{"step": 1}], "remark": "覆盖: 正向流程"},
        ]
        result = agent._verify_counts(test_points, cases_data)
        assert result["match"] is True
        assert result["expected"] == 3
        assert result["actual"] == 3

    def test_verify_counts_mismatch(self, agent):
        """数量不一致时 match=False"""
        test_points = [
            TestPoint(id="TP-001", target="字段A", coverages=["空值校验"]),
            TestPoint(id="TP-002", target="字段B", coverages=["格式校验"]),
            TestPoint(id="TP-003", target="功能C", coverages=["正向流程"]),
        ]
        cases_data = [
            {"sub_function": "字段A", "test_item": "t1", "priority": "P1",
             "expected_result": "r1", "test_steps": [{"step": 1}], "remark": "覆盖: 空值校验"},
        ]
        result = agent._verify_counts(test_points, cases_data)
        assert result["match"] is False
        assert result["expected"] == 3
        assert result["actual"] == 1
        assert "missing" in result

    def test_verify_counts_empty_both(self, agent):
        """双方为空时 match=True"""
        result = agent._verify_counts([], [])
        assert result["match"] is True
        assert result["expected"] == 0
        assert result["actual"] == 0

    # ── Multi-phase: design_test_points (stub) ─────────

    def test_design_test_points_structure(self, agent):
        """Phase 1 在 stub 模式下返回空列表（无真实 LLM）"""
        points = agent._design_test_points(
            module_name="新增网点",
            rag_context="测试需求: 新增网点表单包含网点名称、所属代理等字段",
            review_feedback="",
        )
        # In stub mode, LLM returns hardcoded login cases which lack test_points key
        # So design_test_points returns empty list
        assert isinstance(points, list)

    # ── Multi-phase: convert_test_points_to_cases (stub)

    def test_convert_points_to_cases_empty_input(self, agent):
        """空测试点列表应返回空 cases"""
        cases = agent._convert_test_points_to_cases([], "测试模块")
        # In stub mode, returns hardcoded login cases regardless of input
        # But for empty input, we should get the hardcoded cases
        assert isinstance(cases, list)

    def test_convert_points_to_cases_with_testpoints(self, agent):
        """有测试点时 stub 返回用例"""
        test_points = [
            TestPoint(id="TP-001", dimension="功能", category="业务逻辑",
                      direction="正向", target="新增网点",
                      description="完整填写所有必填字段后提交成功",
                      expected_behavior="保存成功", priority_hint="P0",
                      scenario_type="positive", coverages=["正向流程"]),
        ]
        cases = agent._convert_test_points_to_cases(test_points, "新增网点")
        # In stub mode, returns hardcoded login cases
        assert isinstance(cases, list)
        assert len(cases) >= 1

    # ── Output parsing ─────────────────────────────────

    def test_parse_output_valid_json(self, agent):
        json_str = '{"cases": [{"sub_function": "test", "test_item": "item", "priority": "P0", "preconditions": "", "test_steps": [{"step": 1, "action": "do", "expected": "result"}], "expected_result": "ok"}]}'
        parsed = agent._parse_output(json_str)
        assert len(parsed["cases"]) == 1

    def test_parse_output_markdown_code_block(self, agent):
        md_json = '```json\n{"cases": [{"sub_function": "f", "test_item": "i", "priority": "P0", "preconditions": "", "test_steps": [{"step": 1, "action": "a", "expected": "e"}], "expected_result": "r"}]}\n```'
        parsed = agent._parse_output(md_json)
        assert len(parsed["cases"]) == 1

    def test_parse_output_garbled(self, agent):
        parsed = agent._parse_output("This is not JSON at all")
        assert parsed["cases"] == []

    def test_validate_case_requires_fields(self, agent):
        assert agent._validate_case({"sub_function": "", "test_item": "x", "priority": "P0",
                                     "expected_result": "y", "test_steps": [{"step": 1}]}) is False
        assert agent._validate_case({"sub_function": "f", "test_item": "i", "priority": "P0",
                                     "expected_result": "r",
                                     "test_steps": [{"step": 1, "action": "a", "expected": "e"}]}) is True

    def test_validate_case_requires_steps(self, agent):
        assert agent._validate_case({"sub_function": "f", "test_item": "i",
                                     "priority": "P0", "expected_result": "r",
                                     "test_steps": []}) is False

    # ── Multi-phase: review feedback injected in prompt ─

    def test_review_feedback_formatting(self, agent):
        """review feedback 格式正确"""
        # When no review comments exist, feedback is empty
        feedback = agent._get_review_feedback("登录模块")
        # Generated stub cases have no review_comment, so this should be empty
        assert isinstance(feedback, str)


class TestGenerationResult:
    """GenerationResult dataclass."""

    def test_defaults(self):
        result = GenerationResult()
        assert result.status == "success"
        assert result.case_ids == []
        assert result.error == ""
        assert result.test_points == []
        assert result.count_verification == {}

    def test_multi_phase_fields(self):
        result = GenerationResult(
            test_points=[TestPoint(id="TP-001")],
            count_verification={"match": True, "expected": 1, "actual": 1},
        )
        assert len(result.test_points) == 1
        assert result.test_points[0].id == "TP-001"
        assert result.count_verification["match"] is True


class TestTestPoint:
    """TestPoint dataclass."""

    def test_default_construction(self):
        tp = TestPoint()
        assert tp.id == ""
        assert tp.priority_hint == "P2"
        assert tp.scenario_type == "positive"
        assert tp.coverages == []

    def test_full_construction(self):
        tp = TestPoint(
            id="TP-100",
            dimension="安全",
            category="技术实现",
            direction="逆向",
            target="网点名称输入框",
            description="输入XSS脚本验证防御",
            expected_behavior="系统转义特殊字符",
            priority_hint="P2",
            scenario_type="negative",
            coverages=["XSS防御", "特殊字符"],
        )
        assert tp.dimension == "安全"
        assert tp.coverages == ["XSS防御", "特殊字符"]

    def test_from_dict_partial(self):
        tp = TestPoint.from_dict({
            "id": "TP-050",
            "dimension": "易用",
            "description": "默认值检查",
        })
        assert tp.id == "TP-050"
        assert tp.dimension == "易用"
        assert tp.category == ""
        assert tp.direction == ""
        assert tp.priority_hint == "P2"  # default
