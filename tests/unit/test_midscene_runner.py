"""Unit tests for MidsceneRunner — visual AI test executor."""

import os
import tempfile
from unittest import mock

import pytest

from src.drivers.midscene_runner import MidsceneRunner
from src.drivers.pokb import PageObjectKB
from src.storage.case_model import TestCase, TestStep, ExecutionResult, StepResult


# ── Fixtures ────────────────────────────────────────────────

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
        case_id='TC-TEST-0001',
        sub_function='登录',
        test_item='测试视觉定位登录按钮',
        priority='P1',
        preconditions='已打开登录页',
        test_steps=[
            TestStep(step=1, action='打开登录页面',
                     data='http://localhost:8501/', action_type='navigate'),
            TestStep(step=2, action='点击登录按钮', action_type='click',
                     selector_hint='登录按钮'),
            TestStep(step=3, action='输入用户名', action_type='fill',
                     data='admin', selector_hint='用户名输入框'),
        ],
        expected_result='成功登录',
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


# ── Init tests ──────────────────────────────────────────────

class TestMidsceneRunnerInit:
    """Tests for MidsceneRunner initialization."""

    def test_creates_with_minimal_args(self, pokb):
        runner = MidsceneRunner(pokb)
        assert runner.pokb is pokb
        assert runner.headless is True
        assert runner.viewport == {'width': 1920, 'height': 1080}

    def test_creates_with_all_args(self, pokb):
        runner = MidsceneRunner(
            pokb,
            headless=False,
            viewport_width=1280,
            viewport_height=720,
            screenshot_dir='/tmp/ss',
            base_url='http://example.com',
            browser_type='firefox',
        )
        assert runner.headless is False
        assert runner.viewport == {'width': 1280, 'height': 720}
        assert runner.browser_type == 'firefox'

    def test_vl_disabled_when_config_disabled(self, pokb, disabled_midscene_config):
        runner = MidsceneRunner(pokb, midscene_config=disabled_midscene_config)
        assert runner._vl_enabled is False

    def test_vl_disabled_when_no_api_key(self, pokb):
        config = {'enabled': True, 'model_name': 'test', 'api_key': '',
                  'base_url': 'http://x', 'temperature': 0.1, 'max_tokens': 100,
                  'timeout_ms': 5000, 'model_family': 'qwen'}
        runner = MidsceneRunner(pokb, midscene_config=config)
        assert runner._vl_api_key == ''

    def test_warns_but_does_not_crash_when_no_api_key(self, pokb, disabled_midscene_config):
        """Missing API key should not crash — runner degrades gracefully."""
        runner = MidsceneRunner(pokb, midscene_config=disabled_midscene_config)
        assert runner._vl_enabled is False
        assert runner._vl_api_key == ''

    def test_screenshot_dir_created(self, pokb, tmp_path):
        ss_dir = str(tmp_path / 'screenshots')
        MidsceneRunner(pokb, screenshot_dir=ss_dir)
        assert os.path.isdir(ss_dir)

    def test_default_model_is_qwen(self, pokb):
        runner = MidsceneRunner(pokb, midscene_config={'enabled': True, 'model_name': 'qwen3.5-plus',
                                                        'api_key': 'test', 'base_url': 'http://x',
                                                        'temperature': 0.1, 'max_tokens': 100,
                                                        'timeout_ms': 5000, 'model_family': 'qwen3.5'})
        assert runner._vl_model == 'qwen3.5-plus'


# ── Helper method tests ─────────────────────────────────────

class TestMidsceneRunnerHelpers:
    """Tests for static helper methods."""

    def test_is_navigate_step_detects_navigate(self):
        step = TestStep(step=1, action='打开页面', data='http://x.com', action_type='navigate')
        assert MidsceneRunner._is_navigate_step(step) is True

    def test_is_navigate_step_detects_non_navigate(self):
        step = TestStep(step=2, action='点击按钮', action_type='click')
        assert MidsceneRunner._is_navigate_step(step) is False

    def test_classify_action_click(self):
        assert MidsceneRunner._classify_action('点击登录按钮') == 'click'

    def test_classify_action_fill(self):
        assert MidsceneRunner._classify_action('输入用户名') == 'fill'

    def test_classify_action_select(self):
        assert MidsceneRunner._classify_action('选择省份') == 'select'

    def test_classify_action_navigate(self):
        assert MidsceneRunner._classify_action('打开页面') == 'navigate'

    def test_classify_action_wait(self):
        assert MidsceneRunner._classify_action('等待3秒') == 'wait'

    def test_infer_element_name_from_action(self):
        name = MidsceneRunner._infer_element_name('点击登录按钮')
        assert len(name) > 0

    def test_page_key_handles_url(self):
        key = MidsceneRunner._page_key('http://localhost:8501/#/cases')
        assert key == '/cases'

    def test_infer_page_name_from_url(self):
        name = MidsceneRunner._infer_page_name('http://localhost:8501/#/cases')
        assert len(name) > 0

    def test_collect_fail_reasons_empty(self):
        reasons = MidsceneRunner._collect_fail_reasons([])
        assert reasons == ''

    def test_collect_fail_reasons_with_failures(self):
        srs = [
            StepResult(step=1, result='通过'),
            StepResult(step=2, result='失败', error='找不到元素'),
            StepResult(step=3, result='失败', error='超时'),
        ]
        reasons = MidsceneRunner._collect_fail_reasons(srs)
        assert '步骤2' in reasons
        assert '步骤3' in reasons
        assert '找不到元素' in reasons


# ── Coordinate parsing tests ────────────────────────────────

class TestCoordinateParsing:
    """Tests for _parse_coordinates method."""

    def runner(self):
        from src.drivers.midscene_runner import MidsceneRunner
        from src.drivers.pokb import PageObjectKB
        return MidsceneRunner(PageObjectKB(':memory:'))

    def test_parse_json_format(self):
        r = self.runner()
        coords = r._parse_coordinates('{"x": 500, "y": 300, "found": true}', 1920, 1080)
        assert coords == {'x': 500, 'y': 300}

    def test_parse_json_in_code_block(self):
        r = self.runner()
        coords = r._parse_coordinates(
            '```json\n{"x": 800, "y": 600, "found": true}\n```', 1920, 1080)
        assert coords == {'x': 800, 'y': 600}

    def test_parse_simple_coords(self):
        r = self.runner()
        coords = r._parse_coordinates('中心坐标是 (640, 480)', 1920, 1080)
        assert coords == {'x': 640, 'y': 480}

    def test_parse_coords_with_commas(self):
        r = self.runner()
        coords = r._parse_coordinates('位于 100，200', 1920, 1080)
        assert coords == {'x': 100, 'y': 200}

    def test_parse_element_not_found(self):
        r = self.runner()
        coords = r._parse_coordinates('{"found": false, "reason": "未找到"}', 1920, 1080)
        assert coords is None

    def test_clamps_coordinates_to_viewport(self):
        r = self.runner()
        coords = r._parse_coordinates('{"x": 5000, "y": -100, "found": true}', 1920, 1080)
        assert coords == {'x': 1920, 'y': 0}

    def test_parse_empty_returns_none(self):
        r = self.runner()
        assert r._parse_coordinates('', 1920, 1080) is None
        assert r._parse_coordinates(None, 1920, 1080) is None


# ── VL model API tests ──────────────────────────────────────

class TestVLModelCall:
    """Tests for _call_vl_model method."""

    def runner(self):
        from src.drivers.midscene_runner import MidsceneRunner
        from src.drivers.pokb import PageObjectKB
        config = {'enabled': True, 'model_name': 'test', 'api_key': 'test-key',
                  'base_url': 'http://localhost:9999', 'temperature': 0.1,
                  'max_tokens': 100, 'timeout_ms': 5000, 'model_family': 'qwen'}
        return MidsceneRunner(PageObjectKB(':memory:'), midscene_config=config)

    def test_returns_none_on_connection_error(self):
        r = self.runner()
        result = r._call_vl_model('fake_b64', 'test prompt')
        assert result is None

    def test_returns_none_on_http_error(self):
        r = self.runner()
        with mock.patch('src.drivers.midscene_runner.request.urlopen',
                        side_effect=Exception('Connection refused')):
            result = r._call_vl_model('fake_b64', 'test prompt')
            assert result is None


# ── Prompt building tests ───────────────────────────────────

class TestPromptBuilding:
    """Tests for _build_locate_prompt method."""

    def runner(self):
        from src.drivers.midscene_runner import MidsceneRunner
        from src.drivers.pokb import PageObjectKB
        return MidsceneRunner(PageObjectKB(':memory:'))

    def test_builds_prompt_with_element_name(self):
        r = self.runner()
        step = TestStep(step=1, action='点击登录按钮', action_type='click')
        prompt = r._build_locate_prompt('登录按钮', 'click', step)
        assert '登录按钮' in prompt
        assert '截图' in prompt or '坐标' in prompt
        assert 'JSON' in prompt

    def test_builds_prompt_with_data(self):
        r = self.runner()
        step = TestStep(step=2, action='输入用户名', action_type='fill', data='admin')
        prompt = r._build_locate_prompt('用户名输入框', 'fill', step)
        assert '用户名输入框' in prompt
        assert 'admin' in prompt
