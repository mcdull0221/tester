"""单元测试：ApiRunner（扩展表方案）"""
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

def _make_case(steps=None, base_url="http://test.local", token="", **kw):
    return TestCase(
        sub_function="API test", test_item="test", priority="P0",
        preconditions="none", test_steps=steps or [],
        api_base_url=base_url, api_auth_token=token, exec_mode="api", **kw,
    )

def _step(num=1, action_type="api_call"):
    return TestStep(step=num, action="test", action_type=action_type)

def _detail(method="GET", url="/ping", body="", status=0,
            expected_body="", extract="", headers="", params=""):
    return {
        "api_method": method, "api_url": url, "api_body": body,
        "api_expected_status": status, "api_expected_body": expected_body,
        "api_extract": extract, "api_headers": headers,
        "api_query_params": params,
    }

def _mock_response(status_code=200, json_data=None, text=""):
    resp = MagicMock(spec=httpx.Response)
    resp.status_code = status_code
    resp.text = text or (json.dumps(json_data) if json_data else "")
    resp.json.return_value = json_data or {}
    resp.headers = {"content-type": "application/json"}
    resp.elapsed.total_seconds.return_value = 0.1
    return resp


# ──────────────────────────────────────────────────────────
# 基础执行
# ──────────────────────────────────────────────────────────

class TestBasic:
    def test_no_base_url(self):
        r = ApiRunner(base_url="")
        res = r.execute_case(_make_case(base_url=""))
        assert res.result == "错误"

    def test_empty_steps(self):
        r = ApiRunner(base_url="http://t")
        with patch("httpx.Client") as M:
            c = MagicMock(); c.__enter__ = MagicMock(return_value=c)
            c.__exit__ = MagicMock(return_value=False); M.return_value = c
            res = r.execute_case(_make_case(steps=[]))
        assert res.result == "通过"
        assert res.runner_used == "api"


# ──────────────────────────────────────────────────────────
# HTTP 请求
# ──────────────────────────────────────────────────────────

class TestApiCall:
    def test_get_success(self):
        r = ApiRunner(base_url="http://t")
        s = _step(1); d = _detail(status=200)
        case = _make_case(steps=[s])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.return_value = _mock_response(200, {"ok": 1})
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d})
        assert res.result == "通过"

    def test_post_json_body(self):
        r = ApiRunner(base_url="http://t")
        s = _step(1); d = _detail(method="POST", url="/api", body='{"x":1}')
        case = _make_case(steps=[s])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.return_value = _mock_response(200)
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            r.execute_case(case, api_details={0: d})
            kw = c.request.call_args.kwargs
            assert kw.get("json") == {"x": 1}

    def test_status_mismatch(self):
        r = ApiRunner(base_url="http://t")
        s = _step(1); d = _detail(status=200)
        case = _make_case(steps=[s])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.return_value = _mock_response(500)
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d})
        assert res.result == "失败"
        assert "500" in res.step_results[0].error

    def test_body_assert_pass(self):
        r = ApiRunner(base_url="http://t")
        s = _step(1); d = _detail(expected_body='"code": 0')
        case = _make_case(steps=[s])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.return_value = _mock_response(200, {"code": 0})
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d})
        assert res.result == "通过"

    def test_body_assert_fail(self):
        r = ApiRunner(base_url="http://t")
        s = _step(1); d = _detail(expected_body='"code":999')
        case = _make_case(steps=[s])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.return_value = _mock_response(200, {"code": 0})
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d})
        assert res.result == "失败"

    def test_timeout(self):
        r = ApiRunner(base_url="http://t", timeout=1.0)
        s = _step(1); d = _detail()
        case = _make_case(steps=[s])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.side_effect = httpx.TimeoutException("timeout")
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d})
        assert res.result == "失败"
        assert "超时" in res.step_results[0].error


# ──────────────────────────────────────────────────────────
# 变量提取与模板
# ──────────────────────────────────────────────────────────

class TestVariables:
    def test_extract_jsonpath(self):
        r = ApiRunner(base_url="http://t")
        r._extract_vars({"data": {"id": 123}}, '{"sid": "$.data.id"}')
        assert r._session_vars["sid"] == "123"

    def test_interpolate(self):
        r = ApiRunner(base_url="http://t")
        r._session_vars = {"tok": "abc", "id": "1"}
        assert r._interpolate("/api/{{id}}/{{tok}}") == "/api/1/abc"

    def test_chained_extraction(self):
        r = ApiRunner(base_url="http://t")
        s1 = _step(1); d1 = _detail(extract='{"sid": "$.data.id"}')
        s2 = _step(2); d2 = _detail(url="/api/site/{{sid}}")
        case = _make_case(steps=[s1, s2])
        with patch("httpx.Client") as M:
            c = MagicMock()
            c.request.side_effect = [_mock_response(200, {"data": {"id": 99}}),
                                     _mock_response(200, {"ok": 1})]
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d1, 1: d2})
        assert res.result == "通过"
        url2 = c.request.call_args_list[1].kwargs.get("url", "")
        assert "/api/site/99" in url2


# ──────────────────────────────────────────────────────────
# 多步骤 + 失败中断
# ──────────────────────────────────────────────────────────

class TestMultiStep:
    def test_failure_stops(self):
        r = ApiRunner(base_url="http://t")
        s1, s2 = _step(1), _step(2)
        d1 = _detail(status=200); d2 = _detail(url="/other", status=200)
        case = _make_case(steps=[s1, s2])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.return_value = _mock_response(500)
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d1, 1: d2})
        assert res.result == "失败"
        assert len(res.step_results) == 1

    def test_all_pass(self):
        r = ApiRunner(base_url="http://t")
        s1, s2 = _step(1), _step(2)
        d1 = _detail(status=200); d2 = _detail(url="/b", status=200)
        case = _make_case(steps=[s1, s2])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.request.return_value = _mock_response(200)
            c.__enter__ = MagicMock(return_value=c); c.__exit__ = MagicMock(return_value=False)
            M.return_value = c
            res = r.execute_case(case, api_details={0: d1, 1: d2})
        assert res.result == "通过"
        assert len(res.step_results) == 2

    def test_skip_non_api_action(self):
        r = ApiRunner(base_url="http://t")
        s = _step(1, action_type="click")
        case = _make_case(steps=[s])
        with patch("httpx.Client") as M:
            c = MagicMock(); c.__enter__ = MagicMock(return_value=c)
            c.__exit__ = MagicMock(return_value=False); M.return_value = c
            res = r.execute_case(case, api_details={})
        assert res.result == "通过"
        assert res.step_results[0].result == "跳过"
