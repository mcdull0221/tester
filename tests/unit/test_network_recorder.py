"""单元测试：NetworkRecorder"""
from __future__ import annotations

from unittest.mock import MagicMock

from src.drivers.network_recorder import (
    CapturedRequest,
    NetworkRecorder,
    filter_api_calls,
)


class TestCapturedRequest:
    def test_to_dict(self):
        cr = CapturedRequest(
            method="POST", url="http://api.test/data",
            request_body='{"x":1}', response_status=200,
            response_body='{"ok":true}', duration_ms=150,
            step_index=2,
        )
        d = cr.to_dict()
        assert d["method"] == "POST"
        assert d["response_status"] == 200
        assert d["step_index"] == 2
        assert d["duration_ms"] == 150

    def test_truncation(self):
        cr = CapturedRequest(
            method="GET", url="http://api.test/big",
            response_body="x" * 20000,
        )
        d = cr.to_dict()
        # to_dict 截断到 10000 字符
        assert len(d["response_body"]) == 10000


class TestNetworkRecorder:
    def test_should_filter_static(self):
        assert NetworkRecorder._should_filter("http://x.com/app.js") is True
        assert NetworkRecorder._should_filter("http://x.com/style.css") is True
        assert NetworkRecorder._should_filter("http://x.com/logo.png") is True
        assert NetworkRecorder._should_filter("http://x.com/api/data") is False
        assert NetworkRecorder._should_filter("http://x.com/api/users") is False

    def test_should_filter_internal(self):
        assert NetworkRecorder._should_filter("http://x.com/ws/socket.io") is True
        assert NetworkRecorder._should_filter("http://x.com/__webpack_hmr") is True

    def test_recorder_lifecycle(self):
        """测试录制器的基本生命周期（无真实 Page）。"""
        r = NetworkRecorder()
        assert r._is_recording is False
        assert len(r._responses) == 0

        # Simulate adding responses manually
        r._responses.append(CapturedRequest(
            method="GET", url="http://api/users", response_status=200,
            step_index=1,
        ))
        r._responses.append(CapturedRequest(
            method="POST", url="http://api/orders", response_status=201,
            step_index=2,
        ))

        r.set_current_step(3)
        reliable = r.get_reliable_calls()
        assert len(reliable) == 2  # Both before step 3

        # Mark step 2 as failed
        r.set_current_step(2)
        reliable = r.get_reliable_calls()
        assert len(reliable) == 1  # Only step 1 is reliable


class TestFilterApiCalls:
    def test_include_pattern(self):
        calls = [
            CapturedRequest(method="GET", url="http://api/users"),
            CapturedRequest(method="GET", url="http://api/orders"),
            CapturedRequest(method="POST", url="http://analytics/events"),
        ]
        result = filter_api_calls(calls, include_patterns=[r"/api/"])
        assert len(result) == 2

    def test_exclude_pattern(self):
        calls = [
            CapturedRequest(method="GET", url="http://api/users"),
            CapturedRequest(method="GET", url="http://api/health"),
        ]
        result = filter_api_calls(calls, exclude_patterns=[r"/health"])
        assert len(result) == 1
        assert result[0].url == "http://api/users"

    def test_no_patterns(self):
        calls = [
            CapturedRequest(method="GET", url="http://api/a"),
            CapturedRequest(method="GET", url="http://api/b"),
        ]
        result = filter_api_calls(calls)
        assert len(result) == 2
