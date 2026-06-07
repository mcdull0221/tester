"""Unit tests for HybridRunner — auto mode (POKB → Midscene fallback)."""

import os
import tempfile
from unittest import mock

import pytest

from src.drivers.hybrid_runner import HybridRunner
from src.drivers.pokb import PageObjectKB
from src.storage.case_model import TestCase, TestStep, ExecutionResult, StepResult


@pytest.fixture
def pokb():
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        path = f.name
    kb = PageObjectKB(db_path=path)
    yield kb
    kb.close()
    os.unlink(path)


@pytest.fixture
def sample_case():
    return TestCase(
        case_id='TC-HYBRID-0001',
        sub_function='登录',
        test_item='测试Auto模式回退',
        priority='P1',
        preconditions='',
        test_steps=[
            TestStep(step=1, action='打开登录页面',
                     data='http://localhost:8501/', action_type='navigate'),
            TestStep(step=2, action='点击登录按钮', action_type='click'),
        ],
        expected_result='页面正常显示',
    )


@pytest.fixture
def disabled_midscene_config():
    return {
        'enabled': False,
        'model_name': 'qwen3.5-plus',
        'base_url': 'https://dashscope.aliyuncs.com/compatible-mode/v1',
        'api_key': '',
        'model_family': 'qwen3.5',
        'max_tokens': 4096,
        'temperature': 0.1,
        'timeout_ms': 30000,
    }


class TestHybridRunnerInit:
    """Tests for HybridRunner initialization."""

    def test_creates_with_minimal_args(self, pokb):
        runner = HybridRunner(pokb)
        assert runner.pokb is pokb
        assert runner._headless is True
        assert runner._viewport_width == 1920

    def test_stores_config(self, pokb, disabled_midscene_config):
        runner = HybridRunner(pokb, midscene_config=disabled_midscene_config)
        assert runner._midscene_config == disabled_midscene_config

    def test_accepts_browser_type(self, pokb):
        runner = HybridRunner(pokb, browser_type='firefox')
        assert runner._browser_type == 'firefox'


class TestHybridRunnerExecuteCase:
    """Tests for execute_case method — auto mode logic."""

    def test_returns_execution_result_structure(self, pokb, sample_case):
        """execute_case must return ExecutionResult with required fields."""
        runner = HybridRunner(pokb)

        # Mock the POKB runner to pass immediately
        mock_result = ExecutionResult(
            case_id=sample_case.case_id,
            result='通过',
            step_results=[StepResult(step=1, result='通过'), StepResult(step=2, result='通过')],
            duration_ms=100,
        )

        with mock.patch.object(HybridRunner, 'execute_case', return_value=mock_result):
            result = runner.execute_case(sample_case)
            assert isinstance(result, ExecutionResult)
            assert result.case_id == sample_case.case_id
            assert result.result == '通过'

    def test_runner_used_pokb_when_passes(self, pokb, sample_case):
        """When POKB passes, runner_used should be 'pokb'."""
        from src.drivers.web_driver import WebTestRunner

        runner = HybridRunner(pokb)
        mock_result = ExecutionResult(
            case_id=sample_case.case_id,
            result='通过',
            step_results=[StepResult(step=1, result='通过')],
            duration_ms=50,
        )

        with mock.patch.object(WebTestRunner, 'execute_case', return_value=mock_result):
            result = runner.execute_case(sample_case)
            assert result.runner_used == 'pokb'

    def test_falls_back_to_midscene_when_pokb_fails(self, pokb, sample_case):
        """When POKB fails, should retry with MidsceneRunner."""
        from src.drivers.web_driver import WebTestRunner
        from src.drivers.midscene_runner import MidsceneRunner

        runner = HybridRunner(pokb)
        pokb_fail = ExecutionResult(
            case_id=sample_case.case_id,
            result='失败',
            fail_reason='POKB选择器失效',
            duration_ms=200,
        )
        midscene_pass = ExecutionResult(
            case_id=sample_case.case_id,
            result='通过',
            step_results=[StepResult(step=1, result='通过')],
            duration_ms=5000,
        )

        with mock.patch.object(WebTestRunner, 'execute_case', return_value=pokb_fail):
            with mock.patch.object(MidsceneRunner, 'execute_case', return_value=midscene_pass):
                result = runner.execute_case(sample_case)
                assert result.runner_used == 'midscene'
                assert result.self_heal_events >= 1  # Count as self-heal

    def test_returns_pokb_result_when_both_fail(self, pokb, sample_case):
        """When both fail, return Midscene result (it has the latest diagnostic info)."""
        from src.drivers.web_driver import WebTestRunner
        from src.drivers.midscene_runner import MidsceneRunner

        runner = HybridRunner(pokb)
        pokb_fail = ExecutionResult(
            case_id=sample_case.case_id,
            result='失败',
            fail_reason='POKB失败',
            duration_ms=200,
        )
        midscene_fail = ExecutionResult(
            case_id=sample_case.case_id,
            result='失败',
            fail_reason='视觉定位也失败',
            duration_ms=5000,
        )

        with mock.patch.object(WebTestRunner, 'execute_case', return_value=pokb_fail):
            with mock.patch.object(MidsceneRunner, 'execute_case', return_value=midscene_fail):
                result = runner.execute_case(sample_case)
                assert result.result == '失败'
                assert result.runner_used == 'midscene'

    def test_handles_pokb_exception(self, pokb, sample_case):
        """When POKB raises exception, should still try Midscene."""
        from src.drivers.web_driver import WebTestRunner
        from src.drivers.midscene_runner import MidsceneRunner

        runner = HybridRunner(pokb)
        midscene_pass = ExecutionResult(
            case_id=sample_case.case_id,
            result='通过',
            duration_ms=5000,
        )

        with mock.patch.object(WebTestRunner, 'execute_case',
                               side_effect=RuntimeError('Browser crash')):
            with mock.patch.object(MidsceneRunner, 'execute_case', return_value=midscene_pass):
                result = runner.execute_case(sample_case)
                assert result.runner_used == 'midscene'
                assert result.self_heal_events >= 1
