"""Unit tests for midscene_yaml converter.

Covers all action_type conversions, URL extraction, YAML escaping,
and runner output parsing.
"""
import json
import subprocess
import pytest

from src.storage.case_model import TestCase, TestStep, StepResult
from src.drivers.midscene_yaml import (
    _classify_action_type,
    _extract_element_hint,
    _escape_yaml_string,
    case_to_midscene_yaml,
    parse_runner_output,
    build_step_results,
    get_execution_summary,
    build_midscene_stats,
)


# ── Helpers ──

def _make_case(**kwargs) -> TestCase:
    """Build a TestCase with sensible defaults."""
    defaults = dict(
        sub_function="网点管理",
        test_item="新增网点",
        priority="P1",
        preconditions="已登录系统",
        test_steps=[],
        expected_result="新增成功",
        case_id="TC-TEST-001",
    )
    defaults.update(kwargs)
    return TestCase(**defaults)


def _make_step(step: int = 1, action: str = "", data: str = "",
               expected: str = "", selector_hint: str = "",
               action_type: str = "") -> TestStep:
    """Build a TestStep with sensible defaults."""
    return TestStep(
        step=step, action=action, data=data, expected=expected,
        selector_hint=selector_hint, action_type=action_type,
    )


# ── _classify_action_type tests ──

class TestClassifyActionType:
    def test_click_keywords(self):
        for kw in ["点击登录", "click按钮", "勾选复选框", "取消勾选"]:
            step = _make_step(action=kw)
            assert _classify_action_type(step) == "click", f"Failed for: {kw}"

    def test_input_keywords(self):
        for kw in ["输入用户名", "填写表单", "input密码", "键入搜索"]:
            step = _make_step(action=kw)
            assert _classify_action_type(step) == "input", f"Failed for: {kw}"

    def test_select_keywords(self):
        for kw in ["选择省份", "select城市", "下拉选择", "切换Tab"]:
            step = _make_step(action=kw)
            assert _classify_action_type(step) == "select", f"Failed for: {kw}"

    def test_navigate_keywords(self):
        for kw in ["导航到首页", "打开订单页", "访问系统", "navigate管理"]:
            step = _make_step(action=kw)
            assert _classify_action_type(step) == "navigate", f"Failed for: {kw}"

    def test_wait_keywords(self):
        step = _make_step(action="等待加载")
        assert _classify_action_type(step) == "wait"

    def test_scroll_keywords(self):
        step = _make_step(action="滚动到底部")
        assert _classify_action_type(step) == "scroll"

    def test_assert_keywords(self):
        for kw in ["验证提示信息", "断言成功", "assert页面状态", "确认新增", "检查列表", "校验金额"]:
            step = _make_step(action=kw)
            assert _classify_action_type(step) == "assert", f"Failed for: {kw}"

    def test_drag_keywords(self):
        step = _make_step(action="滑动滑块到最右")
        assert _classify_action_type(step) == "drag"

    def test_fallback_to_act(self):
        step = _make_step(action="自定义操作")
        assert _classify_action_type(step) == "act"

    def test_explicit_action_type_overrides(self):
        step = _make_step(action="点击按钮", action_type="input")
        assert _classify_action_type(step) == "input"


# ── _extract_element_hint tests ──

class TestExtractElementHint:
    def test_selector_hint_priority(self):
        step = _make_step(selector_hint="新增网点按钮")
        hint = _extract_element_hint(step)
        # Should strip trailing "按钮"
        assert hint == "新增网点"

    def test_selector_hint_no_strip(self):
        step = _make_step(selector_hint="用户名")
        assert _extract_element_hint(step) == "用户名"

    def test_quoted_in_action(self):
        step = _make_step(action="点击「登录」按钮")
        assert _extract_element_hint(step) == "登录"

    def test_after_verb_prefix(self):
        step = _make_step(action="点击新增网点按钮")
        hint = _extract_element_hint(step)
        assert "新增网点" in hint

    def test_fallback_to_action(self):
        step = _make_step(action="特殊操作", selector_hint="")
        assert _extract_element_hint(step) == "特殊操作"


# ── _escape_yaml_string tests ──

class TestEscapeYamlString:
    def test_normal_string(self):
        assert _escape_yaml_string("hello") == "hello"

    def test_double_quotes(self):
        assert _escape_yaml_string('say "hi"') == 'say \\"hi\\"'

    def test_backslash(self):
        assert _escape_yaml_string("path\\file") == "path\\\\file"

    def test_chinese(self):
        assert _escape_yaml_string("点击登录") == "点击登录"


# ── case_to_midscene_yaml tests ──

class TestCaseToMidsceneYaml:
    def test_click_step(self):
        case = _make_case(test_steps=[_make_step(action="点击新增网点", selector_hint="新增网点")])
        yaml = case_to_midscene_yaml(case)
        assert '- aiTap: "新增网点"' in yaml

    def test_input_step(self):
        case = _make_case(test_steps=[
            _make_step(action="输入设备编号", data="HB123456", selector_hint="设备编号输入框")
        ])
        yaml = case_to_midscene_yaml(case)
        assert '- aiInput: ["HB123456", "设备编号"]' in yaml  # 前缀"输入框"被清理

    def test_select_step(self):
        case = _make_case(test_steps=[
            _make_step(action="选择所属代理", data="代理A", selector_hint="所属代理")
        ])
        yaml = case_to_midscene_yaml(case)
        assert "在所属代理中选择代理A" in yaml
        assert "aiAct" in yaml

    def test_assert_step(self):
        case = _make_case(test_steps=[
            _make_step(action="验证提示信息", data="新增成功")
        ])
        yaml = case_to_midscene_yaml(case)
        assert '- aiAssert: "新增成功"' in yaml

    def test_wait_step(self):
        case = _make_case(test_steps=[_make_step(action_type="wait", data="3")])
        yaml = case_to_midscene_yaml(case)
        assert "- sleep: 3000" in yaml

    def test_wait_step_default(self):
        case = _make_case(test_steps=[_make_step(action_type="wait")])
        yaml = case_to_midscene_yaml(case)
        assert "- sleep: 3000" in yaml

    def test_scroll_step(self):
        case = _make_case(test_steps=[_make_step(action_type="scroll")])
        yaml = case_to_midscene_yaml(case)
        assert "aiScroll" in yaml
        assert "scrollType" in yaml

    def test_navigate_step(self):
        """Navigate with explicit action_type goes to aiAct (not URL extraction)."""
        case = _make_case(
            target_url="https://example.com/existing",
            test_steps=[_make_step(action_type="navigate", data="/operation/list")]
        )
        yaml = case_to_midscene_yaml(case)
        # With target_url set, navigate step is skipped
        # Without target_url, it extracts the URL
        assert "url:" in yaml

    def test_drag_step_fallback(self):
        case = _make_case(test_steps=[
            _make_step(action="拖拽滑块到最右")
        ])
        yaml = case_to_midscene_yaml(case)
        assert "aiAct" in yaml
        assert "拖拽滑块到最右" in yaml

    def test_unknown_action_fallback(self):
        case = _make_case(test_steps=[_make_step(action="自定义操作")])
        yaml = case_to_midscene_yaml(case)
        assert '- aiAct: "自定义操作"' in yaml

    def test_yamlscape_in_quotes(self):
        """Double quotes in action text are extracted as hint without escaping."""
        case = _make_case(test_steps=[
            _make_step(action='点击"特殊"按钮')
        ])
        yaml = case_to_midscene_yaml(case)
        # _extract_element_hint pulls out the quoted text "特殊" as-is
        assert 'aiTap: "特殊"' in yaml

    def test_bridge_mode(self):
        case = _make_case(test_steps=[_make_step(action="点击", selector_hint="按钮")])
        yaml = case_to_midscene_yaml(case, use_bridge=True)
        assert "bridgeMode: newTabWithUrl" in yaml

    def test_no_bridge_mode_by_default(self):
        case = _make_case(test_steps=[_make_step(action="点击", selector_hint="按钮")])
        yaml = case_to_midscene_yaml(case)
        assert "bridgeMode" not in yaml

    def test_url_from_target_url(self):
        case = _make_case(
            target_url="https://example.com/#/test",
            test_steps=[_make_step(action="点击", selector_hint="按钮")]
        )
        yaml = case_to_midscene_yaml(case)
        assert "url: https://example.com/#/test" in yaml

    def test_url_extracted_from_step1_data(self):
        """When target_url is empty, URL is extracted from Step 1's data field."""
        case = _make_case(
            target_url="",
            test_steps=[_make_step(action_type="navigate", data="/operation/list")]
        )
        yaml = case_to_midscene_yaml(case)
        # Should extract from global config + hash routing
        assert "url:" in yaml
        assert "/operation/list" in yaml

    def test_navigate_skipped_when_url_set(self):
        """Navigate step should be skipped when URL is already in target."""
        case = _make_case(
            target_url="https://example.com/#/page",
            test_steps=[
                _make_step(action_type="navigate", data="/page"),
                _make_step(action="点击按钮", selector_hint="提交"),
            ]
        )
        yaml = case_to_midscene_yaml(case)
        lines = yaml.split('\n')
        flow_lines = [l for l in lines if l.strip().startswith('- ai')]
        # Only 1 flow line (the click), navigate is skipped
        assert len(flow_lines) == 1
        assert "aiTap" in flow_lines[0]

    def test_multiple_steps(self):
        case = _make_case(test_steps=[
            _make_step(action="点击新增", selector_hint="新增网点"),
            _make_step(action="输入编号", data="HB123", selector_hint="编号框"),
            _make_step(action="验证提示", data="成功"),
        ])
        yaml = case_to_midscene_yaml(case)
        assert yaml.count("- ai") >= 3


# ── parse_runner_output tests ──

class TestParseRunnerOutput:
    def test_parse_step_result(self):
        lines = [
            '{"type": "step_result", "step": 1, "result": "pass", "duration": 1234}',
        ]
        parsed = parse_runner_output(lines)
        assert len(parsed) == 1
        assert parsed[0]["type"] == "step_result"
        assert parsed[0]["result"] == "pass"

    def test_parse_complete(self):
        lines = [
            '{"type": "step_result", "step": 1, "result": "pass", "duration": 100}',
            '{"type": "complete", "result": "pass", "passed": 1, "failed": 0, "total": 1}',
        ]
        parsed = parse_runner_output(lines)
        assert len(parsed) == 2

    def test_skip_empty_lines(self):
        lines = ['', '{"type": "step_result", "step": 1, "result": "pass", "duration": 100}', '']
        parsed = parse_runner_output(lines)
        assert len(parsed) == 1

    def test_skip_non_json_lines(self):
        lines = [
            '[midscene-runner] Mode: bridge',
            '{"type": "step_result", "step": 1, "result": "pass", "duration": 100}',
        ]
        parsed = parse_runner_output(lines)
        assert len(parsed) == 1

    def test_empty_input(self):
        assert parse_runner_output([]) == []


# ── build_step_results tests ──

class TestBuildStepResults:
    def test_build_from_parsed(self):
        parsed = [
            {"type": "step_result", "step": 1, "result": "pass", "duration": 500},
            {"type": "step_result", "step": 2, "result": "fail", "duration": 3000, "error": "元素未找到"},
            {"type": "complete", "result": "fail"},
        ]
        results = build_step_results(parsed)
        assert len(results) == 2
        assert results[0].result == "通过"
        assert results[0].duration_ms == 500
        assert results[1].result == "失败"
        assert results[1].error == "元素未找到"

    def test_empty_parsed(self):
        assert build_step_results([]) == []


# ── get_execution_summary tests ──

class TestGetExecutionSummary:
    def test_summary_from_complete(self):
        parsed = [
            {"type": "step_result", "step": 1, "result": "pass"},
            {"type": "complete", "result": "pass", "passed": 1, "failed": 0, "total": 1},
        ]
        summary = get_execution_summary(parsed)
        assert summary["result"] == "通过"
        assert summary["passed"] == 1
        assert summary["failed"] == 0
        assert summary["total"] == 1

    def test_summary_fail(self):
        parsed = [
            {"type": "complete", "result": "fail", "passed": 0, "failed": 1, "total": 1, "error": "timeout"},
        ]
        summary = get_execution_summary(parsed)
        assert summary["result"] == "失败"
        assert summary["error"] == "timeout"

    def test_summary_no_complete(self):
        summary = get_execution_summary([{"type": "step_result", "step": 1, "result": "pass"}])
        assert summary["result"] == "错误"
        assert summary["total"] == 0


# ── build_midscene_stats tests ──

class TestBuildMidsceneStats:
    def test_stats_with_cached_steps(self):
        parsed = [
            {"type": "step_result", "step": 1, "result": "pass", "duration": 100, "cached": True},
            {"type": "step_result", "step": 2, "result": "pass", "duration": 3000, "cached": False},
            {"type": "step_result", "step": 3, "result": "pass", "duration": 150, "cached": True},
        ]
        stats = build_midscene_stats(parsed)
        assert stats is not None
        assert stats["total_steps"] == 3
        assert stats["ai_calls"] == 1
        assert stats["cache_hits"] == 2
        assert len(stats["step_details"]) == 3
        assert stats["step_details"][0]["cached"] is True
        assert stats["step_details"][1]["cached"] is False

    def test_stats_all_ai_calls(self):
        parsed = [
            {"type": "step_result", "step": 1, "result": "pass", "duration": 5000, "cached": False},
            {"type": "step_result", "step": 2, "result": "fail", "duration": 4000, "cached": False, "error": "timeout"},
        ]
        stats = build_midscene_stats(parsed)
        assert stats["ai_calls"] == 2
        assert stats["cache_hits"] == 0

    def test_stats_no_steps(self):
        stats = build_midscene_stats([{"type": "complete", "result": "pass"}])
        assert stats is None

    def test_stats_empty(self):
        stats = build_midscene_stats([])
        assert stats is None


# ── run_midscene_subprocess tests ──

class TestRunMidsceneSubprocess:
    """Tests for the unified Node.js subprocess execution function."""

    def test_returns_error_when_no_node(self, monkeypatch):
        """When node binary is missing, returns error ExecutionResult."""
        from src.drivers.midscene_yaml import run_midscene_subprocess

        def mock_popen(*args, **kwargs):
            raise FileNotFoundError("node not found")

        monkeypatch.setattr("src.drivers.midscene_yaml.subprocess.Popen", mock_popen)

        case = _make_case(
            test_steps=[_make_step(action="点击", selector_hint="按钮")]
        )
        result = run_midscene_subprocess(case, mode="playwright")
        assert result.result == "错误"
        assert "node" in result.fail_reason.lower() or "执行异常" in result.actual_result

    def test_returns_error_on_timeout(self, monkeypatch):
        """When process hangs and timeout fires, returns timeout error."""
        from src.drivers.midscene_yaml import run_midscene_subprocess
        import io
        import threading

        class HangingProcess:
            """Simulates a process that never finishes."""
            pid = 99999
            def __init__(self, *a, **kw):
                self.stderr = io.StringIO("hanging...\n")
            def poll(self):
                return None  # Always running
            def communicate(self, timeout=None):
                return ("", "")
            def kill(self):
                pass

        monkeypatch.setattr("src.drivers.midscene_yaml.subprocess.Popen", HangingProcess)

        case = _make_case(
            test_steps=[_make_step(action="点击", selector_hint="按钮")]
        )
        result = run_midscene_subprocess(case, mode="playwright")
        assert result.result == "错误"
        assert "超时" in result.actual_result

    def test_builds_correct_command_for_cdp(self, monkeypatch):
        """CDP mode passes --cdp flag to node runner."""
        from src.drivers.midscene_yaml import run_midscene_subprocess
        import io

        captured_cmd = []

        class MockProcess:
            pid = 12345
            def __init__(self, cmd, **kw):
                captured_cmd.extend(cmd)
                stdout_json = '{"type": "step_result", "step": 1, "result": "pass", "duration": 100}\n{"type": "complete", "result": "pass", "passed": 1, "failed": 0, "total": 1}'
                self.stdout = io.StringIO(stdout_json)
                self.stderr = io.StringIO("")
                self.returncode = 0
            def poll(self):
                return self.returncode
            def communicate(self, timeout=None):
                return (self.stdout.getvalue(), "")
            def kill(self):
                pass

        monkeypatch.setattr("src.drivers.midscene_yaml.subprocess.Popen", MockProcess)

        case = _make_case(
            test_steps=[_make_step(action="点击", selector_hint="按钮")]
        )
        result = run_midscene_subprocess(
            case, mode="playwright", cdp_endpoint="ws://127.0.0.1:9222/devtools"
        )

        assert "--cdp" in captured_cmd
        assert "ws://127.0.0.1:9222/devtools" in captured_cmd
        assert result.result == "通过"
        assert result.runner_used == "midscene"

    def test_builds_correct_command_for_bridge(self, monkeypatch):
        """Bridge mode passes --mode bridge to node runner."""
        from src.drivers.midscene_yaml import run_midscene_subprocess
        import io

        captured_cmd = []

        class MockProcess:
            pid = 12345
            returncode = 0
            def __init__(self, cmd, **kw):
                captured_cmd.extend(cmd)
                stdout_json = '{"type": "complete", "result": "pass", "passed": 0, "failed": 0, "total": 0}'
                self.stdout = io.StringIO(stdout_json)
                self.stderr = io.StringIO("")
            def poll(self):
                return self.returncode
            def communicate(self, timeout=None):
                return (self.stdout.getvalue(), "")
            def kill(self):
                pass

        monkeypatch.setattr("src.drivers.midscene_yaml.subprocess.Popen", MockProcess)

        case = _make_case(
            target_url="https://example.com",
            test_steps=[_make_step(action="点击", selector_hint="按钮")]
        )
        result = run_midscene_subprocess(case, mode="bridge")

        assert "--mode" in captured_cmd
        mode_idx = captured_cmd.index("--mode")
        assert captured_cmd[mode_idx + 1] == "bridge"

    def test_returns_midscene_stats(self, monkeypatch):
        """When Node.js runner returns cached steps, stats are populated."""
        from src.drivers.midscene_yaml import run_midscene_subprocess
        import io

        class MockProcess:
            pid = 12345
            def __init__(self, cmd, **kw):
                stdout_json = (
                    '{"type": "step_result", "step": 1, "result": "pass", "duration": 100, "cached": true}\n'
                    '{"type": "step_result", "step": 2, "result": "pass", "duration": 3000, "cached": false}\n'
                    '{"type": "complete", "result": "pass", "passed": 2, "failed": 0, "total": 2}'
                )
                self.stdout = io.StringIO(stdout_json)
                self.stderr = io.StringIO("")
                self.returncode = 0
            def poll(self):
                return self.returncode
            def communicate(self, timeout=None):
                return (self.stdout.getvalue(), "")
            def kill(self):
                pass

        monkeypatch.setattr("src.drivers.midscene_yaml.subprocess.Popen", MockProcess)

        case = _make_case(
            test_steps=[
                _make_step(action="点击", selector_hint="按钮"),
                _make_step(action="验证", data="成功"),
            ]
        )
        result = run_midscene_subprocess(case, mode="playwright")

        assert result.midscene_stats is not None
        assert result.midscene_stats["total_steps"] == 2
        assert result.midscene_stats["cache_hits"] == 1
        assert result.midscene_stats["ai_calls"] == 1
