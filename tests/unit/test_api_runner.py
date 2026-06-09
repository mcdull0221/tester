"""单元测试：ApiRunner"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest

from src.drivers.api_runner import ApiRunner
from src.storage.case_model import TestCase, TestStep


# ──────────────────────────────────────────────────────────
# 辅助工厂
# ──────────────────────────────────────────────────────────

def _make_case(
    steps: list[TestStep] | None = None,
    base_url: str = "http://test.local",
    token: str = "",
    **kwargs,
) -> TestCase:
    return TestCase(
        sub_function="API test",
        test_item="test",
        priority="P0",
        preconditions="none",
        test_steps=steps or [],
        api_base_url=base_url,
        api_auth_token=token,
        exec_mode="api",
        **kwargs,
    )


def _make_step(
    step_num: int = 1,
    action_type: str = "api_call",
    api_method: str = "GET",
    api_url: str = "/ping",
    api_body: str = "",
    api_expected_status: int = 0,  # 0 = 不检查状态码
    api_expected_body: str = "",
    api_extract: str = "",
    api_headers: str = "",
    api_query_params: str = "",
) -> TestStep:
    return TestStep(
        step=step_num, action="test", action_type=action_type,
        api_method=api_method, api_url=api_url, api_body=api_body,
        api_expected_status=api_expected_status,
        api_expected_body=api_expected_body,
        api_extract=api_extract, api_headers=api_headers,
        api_query_params=api_query_params,
    )


def _mock_response(status_code=200, json_data=None, text="", elapsed_s=0.1):
    """创建模拟的 httpx.Response。"""
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.text = text or json.dumps(json_data) if json_data else ""
    resp.json.return_value = json_data or {}
    resp.headers = {"content-type": "application/json"}
    resp.elapsed.total_seconds.return_value = elapsed_s
    return resp


# ──────────────────────────────────────────────────────────
# 基础执行测试
# ──────────────────────────────────────────────────────────

class TestApiRunnerBasic:
    def test_no_base_url_returns_error(self):
        runner = ApiRunner(base_url="")
        case = _make_case(base_url="")
        result = runner.execute_case(case)
        assert result.result == "错误"
        assert "base_url" in result.fail_reason

    def test_empty_steps_returns_pass(self):
        runner = ApiRunner(base_url="http://test.local")
        case = _make_case(steps=[])
        with patch.object(runner, "_client") as mock_client:
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            result = runner.execute_case(case)
        assert result.result == "通过"
        assert result.runner_used == "api"

    def test_runner_used_is_api(self):
        runner = ApiRunner(base_url="http://test.local")
        case = _make_case(steps=[])
        with patch.object(runner, "_client") as mock_client:
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            result = runner.execute_case(case)
        assert result.runner_used == "api"


# ──────────────────────────────────────────────────────────
# HTTP 请求执行
# ──────────────────────────────────────────────────────────

class TestApiCall:
    def test_successful_get(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step(api_method="GET", api_url="/ping", api_expected_status=200)
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.return_value = _mock_response(200, {"status": "ok"})
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"
            assert len(result.step_results) == 1
            assert result.step_results[0].result == "通过"

    def test_post_with_json_body(self):
        runner = ApiRunner(base_url="http://test.local")
        body = json.dumps({"name": "test site"})
        step = _make_step(
            api_method="POST", api_url="/api/site",
            api_body=body, api_expected_status=200,
        )
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.return_value = _mock_response(200, {"code": 0})
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"
            mock_client.request.assert_called_once()
            call_kwargs = mock_client.request.call_args
            assert call_kwargs.kwargs.get("json") == {"name": "test site"}

    def test_status_code_mismatch(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step(step_num=1, api_expected_status=200)
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.return_value = _mock_response(500, {"error": "fail"})
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "失败"
            assert "500" in result.step_results[0].error

    def test_body_assertion_pass(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step(
            api_expected_body='"code": 0',  # 注意 json.dumps 输出有空格
        )
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            resp = _mock_response(200, {"code": 0, "message": "ok"})
            mock_client.request.return_value = resp
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"

    def test_body_assertion_fail(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step(
            api_expected_body='"code":999',
            api_expected_status=0,
        )
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            resp = _mock_response(200, {"code": 0})
            mock_client.request.return_value = resp
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "失败"
            assert "断言失败" in result.step_results[0].error

    def test_timeout_error(self):
        runner = ApiRunner(base_url="http://test.local", timeout=1.0)
        step = _make_step()
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.side_effect = httpx.TimeoutException("timeout")
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "失败"
            assert "超时" in result.step_results[0].error

    def test_connection_error(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step()
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.side_effect = httpx.ConnectError("connection refused")
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "失败"
            assert "请求错误" in result.step_results[0].error


# ──────────────────────────────────────────────────────────
# 变量提取与模板替换
# ──────────────────────────────────────────────────────────

class TestVariableExtraction:
    def test_extract_simple_jsonpath(self):
        runner = ApiRunner(base_url="http://test.local")
        data = {"data": {"id": 12345, "name": "site1"}}
        runner._extract_vars(data, '{"site_id": "$.data.id"}')
        assert runner._session_vars["site_id"] == "12345"

    def test_extract_nested_jsonpath(self):
        runner = ApiRunner(base_url="http://test.local")
        data = {"data": {"user": {"token": "abc-123"}}}
        runner._extract_vars(data, '{"auth": "$.data.user.token"}')
        assert runner._session_vars["auth"] == "abc-123"

    def test_extract_list_index(self):
        runner = ApiRunner(base_url="http://test.local")
        data = {"items": [{"id": 1}, {"id": 2}]}
        runner._extract_vars(data, '{"first": "$.items.0.id"}')
        assert runner._session_vars["first"] == "1"

    def test_interpolate_replaces_vars(self):
        runner = ApiRunner(base_url="http://test.local")
        runner._session_vars = {"token": "my-jwt", "id": "42"}
        result = runner._interpolate("/api/user/{{id}}/token/{{token}}")
        assert result == "/api/user/42/token/my-jwt"

    def test_interpolate_keeps_unresolved(self):
        runner = ApiRunner(base_url="http://test.local")
        result = runner._interpolate("/api/{{unknown}}")
        assert result == "/api/{{unknown}}"

    def test_extract_during_api_call(self):
        """测试完整流程：请求 → 提取变量 → 后续步骤使用。"""
        runner = ApiRunner(base_url="http://test.local")
        step1 = _make_step(
            step_num=1, api_method="POST", api_url="/api/site",
            api_body='{"name": "test"}',
            api_extract='{"site_id": "$.data.id"}',
            api_expected_status=0,
        )
        step2 = _make_step(
            step_num=2, api_method="GET", api_url="/api/site/{{site_id}}",
            api_expected_status=200,
        )
        case = _make_case(steps=[step1, step2])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            resp1 = _mock_response(200, {"data": {"id": 999}})
            resp2 = _mock_response(200, {"name": "test"})
            mock_client.request.side_effect = [resp1, resp2]
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"
            assert len(result.step_results) == 2
            # 第二次调用的 URL 应该包含了变量替换
            second_call = mock_client.request.call_args_list[1]
            assert "/api/site/999" in second_call.args[1]


# ──────────────────────────────────────────────────────────
# 断言步骤
# ──────────────────────────────────────────────────────────

class TestAssertSteps:
    def test_assert_status_pass(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step(action_type="assert_status", api_url="/health", api_expected_status=200)
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.return_value = _mock_response(200)
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"

    def test_assert_body_pass(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step(
            action_type="assert_body", api_url="/status",
            api_expected_body='"ok": true',
        )
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.return_value = _mock_response(200, {"ok": True})
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"

    def test_unknown_action_type_skipped(self):
        runner = ApiRunner(base_url="http://test.local")
        step = _make_step(action_type="click")
        case = _make_case(steps=[step])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"
            assert result.step_results[0].result == "跳过"


# ──────────────────────────────────────────────────────────
# 多步骤失败中断
# ──────────────────────────────────────────────────────────

class TestMultiStep:
    def test_failure_stops_execution(self):
        runner = ApiRunner(base_url="http://test.local")
        step1 = _make_step(step_num=1, api_expected_status=200)
        step2 = _make_step(step_num=2, api_url="/other", api_expected_status=200)
        case = _make_case(steps=[step1, step2])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.return_value = _mock_response(500)
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "失败"
            # step2 应该没有被执行（只有 step1 的失败结果）
            assert len(result.step_results) == 1

    def test_all_pass(self):
        runner = ApiRunner(base_url="http://test.local")
        step1 = _make_step(step_num=1, api_expected_status=200)
        step2 = _make_step(step_num=2, api_url="/other", api_expected_status=200)
        case = _make_case(steps=[step1, step2])

        with patch("httpx.Client") as MockClient:
            mock_client = MagicMock()
            mock_client.request.return_value = _mock_response(200)
            mock_client.__enter__ = MagicMock(return_value=mock_client)
            mock_client.__exit__ = MagicMock(return_value=False)
            MockClient.return_value = mock_client

            result = runner.execute_case(case)
            assert result.result == "通过"
            assert len(result.step_results) == 2
