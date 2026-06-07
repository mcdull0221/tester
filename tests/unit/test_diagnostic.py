"""Unit tests for DiagnosticAgent — failure analysis."""

import pytest
from src.agents.diagnostic import DiagnosticAgent, DiagnosisResult


class TestDiagnosisResult:
    """Tests for the DiagnosisResult frozen dataclass."""

    def test_create_bug_result(self):
        result = DiagnosisResult(
            is_bug=True,
            root_cause="断言失败",
            confidence=0.9,
            suggestion="检查业务逻辑",
            should_create_defect=True,
        )
        assert result.is_bug is True
        assert result.root_cause == "断言失败"
        assert result.confidence == 0.9
        assert result.should_create_defect is True

    def test_create_env_result(self):
        result = DiagnosisResult(
            is_bug=False,
            root_cause="超时",
            confidence=0.6,
            suggestion="检查网络",
            should_create_defect=False,
        )
        assert result.is_bug is False
        assert result.root_cause == "超时"
        assert not result.should_create_defect

    def test_default_raw_output(self):
        result = DiagnosisResult(
            is_bug=False,
            root_cause="未知",
            confidence=0.0,
            suggestion="",
            should_create_defect=False,
        )
        assert result.raw_output == ""

    def test_immutable(self):
        result = DiagnosisResult(
            is_bug=True, root_cause="超时", confidence=0.5,
            suggestion="fix", should_create_defect=True,
        )
        with pytest.raises(Exception):
            result.is_bug = False  # frozen dataclass


class TestDiagnosticAgent:
    """Tests for DiagnosticAgent."""

    def test_init_default(self):
        agent = DiagnosticAgent()
        assert agent is not None
        assert agent._system_prompt

    def test_root_causes_valid(self):
        agent = DiagnosticAgent()
        expected = ("选择器失效", "页面结构变更", "超时", "断言失败", "环境问题", "未知")
        assert agent.ROOT_CAUSES == expected

    def test_diagnose_nonexistent_exec(self):
        """Unknown exec_id returns stub result."""
        agent = DiagnosticAgent()
        result = agent.diagnose("EXEC-NONEXISTENT")
        assert result.root_cause == "未知"
        assert result.confidence == 0.0
        assert result.suggestion == "执行记录不存在"

    def test_diagnose_with_stub_llm(self):
        """With no real LLM key, stub diagnosis is returned."""
        agent = DiagnosticAgent()
        result = agent.diagnose("EXEC-20260522-9999")
        # Stub should return a known root cause from the valid set
        assert result.root_cause in agent.ROOT_CAUSES
        assert 0.0 <= result.confidence <= 1.0

    def test_parse_output_direct_json(self):
        agent = DiagnosticAgent()
        raw = '{"is_bug": true, "root_cause": "断言失败", "confidence": 0.85, "suggestion": "检查", "should_create_defect": true}'
        result = agent._parse_output(raw)
        assert result.is_bug is True
        assert result.root_cause == "断言失败"
        assert result.confidence == 0.85

    def test_parse_output_markdown_block(self):
        agent = DiagnosticAgent()
        raw = 'some text\n```json\n{"is_bug": false, "root_cause": "超时", "confidence": 0.5, "suggestion": "retry", "should_create_defect": false}\n```\nmore text'
        result = agent._parse_output(raw)
        assert result.is_bug is False
        assert result.root_cause == "超时"

    def test_parse_output_fallback(self):
        agent = DiagnosticAgent()
        raw = "not valid json at all"
        result = agent._parse_output(raw)
        # Falls back to stub
        assert result.is_bug is True
        assert result.root_cause == "选择器失效"
        assert result.confidence == 0.7
        assert result.suggestion.startswith("[Stub diagnosis]")


class TestDiagnosticAgentBuildMessage:
    """Tests for _build_user_message — pure string building."""

    def test_build_message_basic(self):
        agent = DiagnosticAgent()
        context = {
            "exec_id": "EXEC-001",
            "case_id": "TC-001",
            "exec_result": "失败",
            "fail_reason": "元素未找到: #login-btn",
            "exec_at": "2026-05-22T10:00:00+00:00",
            "session_id": "S-1",
            "step_results": [],
            "recent_history": [],
        }
        msg = agent._build_user_message(context)
        assert "执行失败分析请求" in msg
        assert "EXEC-001" in msg
        assert "TC-001" in msg

    def test_build_message_with_step_results(self):
        agent = DiagnosticAgent()
        context = {
            "exec_id": "EXEC-002",
            "case_id": "TC-002",
            "exec_result": "失败",
            "fail_reason": "",
            "exec_at": "2026-05-22T10:00:00+00:00",
            "session_id": "S-2",
            "step_results": [
                {"step": "打开登录页", "result": "通过", "error": "", "duration_ms": 500},
                {"step": "输入用户名", "result": "失败", "error": "找不到元素", "duration_ms": 3000},
            ],
            "recent_history": [],
        }
        msg = agent._build_user_message(context)
        assert "步骤执行结果" in msg
        assert "打开登录页" in msg
        assert "找不到元素" in msg

    def test_build_message_with_recent_history(self):
        agent = DiagnosticAgent()
        context = {
            "exec_id": "EXEC-003",
            "case_id": "TC-003",
            "exec_result": "失败",
            "fail_reason": "Timeout",
            "exec_at": "2026-05-22T10:00:00+00:00",
            "session_id": "S-3",
            "step_results": [],
            "recent_history": [
                {"exec_id": "EXEC-001", "exec_result": "通过", "fail_reason": "", "exec_at": "2026-05-21T10:00:00+00:00"},
                {"exec_id": "EXEC-002", "exec_result": "失败", "fail_reason": "Timeout", "exec_at": "2026-05-22T09:00:00+00:00"},
            ],
        }
        msg = agent._build_user_message(context)
        assert "最近执行历史" in msg
        assert "EXEC-001" in msg
        assert "EXEC-002" in msg

    def test_build_message_with_fail_reason(self):
        agent = DiagnosticAgent()
        context = {
            "exec_id": "EXEC-004",
            "case_id": "TC-004",
            "exec_result": "失败",
            "fail_reason": "断言失败: expected True got False",
            "exec_at": "2026-05-22T10:00:00+00:00",
            "session_id": "S-4",
            "step_results": [],
            "recent_history": [],
        }
        msg = agent._build_user_message(context)
        assert "失败原因" in msg
        assert "断言失败" in msg

    def test_build_message_empty_context_minimal(self):
        agent = DiagnosticAgent()
        context = {
            "exec_id": "",
            "case_id": "",
            "exec_result": "",
            "fail_reason": "",
            "exec_at": "",
            "session_id": "",
            "step_results": [],
            "recent_history": [],
        }
        msg = agent._build_user_message(context)
        # Should not crash with empty data
        assert "执行失败分析请求" in msg

    def test_build_message_unusual_characters(self):
        agent = DiagnosticAgent()
        context = {
            "exec_id": "EXEC-'\"<>&",
            "case_id": "TC-测试-001",
            "exec_result": "失败",
            "fail_reason": "Error: <div> not found",
            "exec_at": "2026-05-22T10:00:00+00:00",
            "session_id": "S-1",
            "step_results": [
                {"step": "步骤 with /slash/", "result": "失败", "error": "JSON: {\"key\":\"val\"}", "duration_ms": 100},
            ],
            "recent_history": [],
        }
        msg = agent._build_user_message(context)
        # Should handle special characters without crashing
        assert "EXEC-" in msg
        assert "TC-测试-001" in msg


class TestDiagnosticAgentCallLLM:
    """Tests for _call_llm delegation to LLMClient."""

    def test_call_llm_returns_string(self):
        agent = DiagnosticAgent()
        result = agent._call_llm("system prompt", "user message")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_call_llm_with_different_temperatures(self):
        agent = DiagnosticAgent()
        r1 = agent._call_llm("sys", "user")
        assert isinstance(r1, str)

