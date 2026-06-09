"""网络请求录制器 — 在 Playwright 页面上拦截 API 请求/响应。

在功能测试执行时自动录制所有 API 调用，
用于生成接口测试用例的种子数据。
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from typing import Any

from loguru import logger
from playwright.sync_api import Page


# 静态资源过滤模式（不录制）
_STATIC_PATTERN = re.compile(
    r"\.(js|css|png|jpg|jpeg|gif|svg|woff|woff2|ttf|eot|ico|map)(\?|$)",
    re.IGNORECASE,
)

# 内部通信过滤（WebSocket、SSE 等）
_INTERNAL_PATTERN = re.compile(
    r"(websocket|sockjs|socket\.io|__webpack|hot-update|vite)",
    re.IGNORECASE,
)


@dataclass
class CapturedRequest:
    """一条录制到的 API 请求。"""
    method: str
    url: str
    request_headers: dict = field(default_factory=dict)
    request_body: str = ""
    response_status: int = 0
    response_body: str = ""
    response_headers: dict = field(default_factory=dict)
    duration_ms: int = 0
    timestamp: float = 0.0
    step_index: int = -1      # 录制时所在的步骤序号（-1 = 未知）

    def to_dict(self) -> dict:
        return {
            "method": self.method,
            "url": self.url,
            "request_headers": self.request_headers,
            "request_body": self.request_body,
            "response_status": self.response_status,
            "response_body": self.response_body[:10000],  # 截断大响应
            "duration_ms": self.duration_ms,
            "step_index": self.step_index,
        }


class NetworkRecorder:
    """Playwright 页面网络请求录制器。

    Usage:
        recorder = NetworkRecorder()
        recorder.start(page)
        # ... 执行测试步骤 ...
        recorder.set_current_step(3)
        # ... 更多步骤 ...
        requests = recorder.stop()
    """

    def __init__(self):
        self._requests: dict[str, dict] = {}   # url → request info (pending)
        self._responses: list[CapturedRequest] = []
        self._current_step: int = 0
        self._is_recording: bool = False
        self._page: Page | None = None

    def start(self, page: Page) -> None:
        """在页面上注册网络拦截器。"""
        self._page = page
        self._is_recording = True
        self._requests.clear()
        self._responses.clear()

        page.on("request", self._on_request)
        page.on("response", self._on_response)
        logger.debug("[Recorder] 网络录制已启动")

    def stop(self) -> list[CapturedRequest]:
        """停止录制，返回录制到的 API 请求列表。"""
        self._is_recording = False
        if self._page:
            try:
                self._page.remove_listener("request", self._on_request)
                self._page.remove_listener("response", self._on_response)
            except Exception:
                pass
        logger.info(f"[Recorder] 录制停止，共 {len(self._responses)} 条 API 请求")
        return list(self._responses)

    def set_current_step(self, step: int) -> None:
        """标记当前执行到第几步（用于失败时区分可信录制）。"""
        self._current_step = step

    def get_reliable_calls(self) -> list[CapturedRequest]:
        """获取"可信录制" — 只到失败步骤之前的请求。"""
        return [r for r in self._responses if r.step_index < self._current_step]

    def _on_request(self, request) -> None:
        """请求发出时记录。"""
        if not self._is_recording:
            return
        url = request.url
        if self._should_filter(url):
            return

        self._requests[url] = {
            "method": request.method,
            "url": url,
            "headers": dict(request.headers) if request.headers else {},
            "body": request.post_data or "",
            "timestamp": int(time.time() * 1000),
        }

    def _on_response(self, response) -> None:
        """响应返回时记录。"""
        if not self._is_recording:
            return
        url = response.url
        if self._should_filter(url):
            return

        req_info = self._requests.pop(url, {})
        if not req_info:
            return

        # 读取响应体（仅 JSON/文本）
        body_text = ""
        try:
            ct = response.headers.get("content-type", "")
            if "json" in ct or "text" in ct:
                body_text = response.text()
                if len(body_text) > 10000:
                    body_text = body_text[:10000] + "...(truncated)"
        except Exception:
            pass

        now = int(time.time() * 1000)
        captured = CapturedRequest(
            method=req_info.get("method", response.request.method),
            url=url,
            request_headers=req_info.get("headers", {}),
            request_body=req_info.get("body", ""),
            response_status=response.status,
            response_body=body_text,
            response_headers=dict(response.headers) if response.headers else {},
            duration_ms=now - req_info.get("timestamp", now),
            timestamp=req_info.get("timestamp", now) / 1000.0,
            step_index=self._current_step,
        )
        self._responses.append(captured)

    @staticmethod
    def _should_filter(url: str) -> bool:
        """判断 URL 是否应被过滤（静态资源、内部通信）。"""
        return bool(_STATIC_PATTERN.search(url) or _INTERNAL_PATTERN.search(url))


def filter_api_calls(
    calls: list[CapturedRequest],
    include_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
) -> list[CapturedRequest]:
    """过滤录制到的 API 请求。

    Args:
        calls: 录制到的请求列表
        include_patterns: URL 白名单（正则），None = 不过滤
        exclude_patterns: URL 黑名单（正则），None = 不过滤
    """
    result = calls

    if include_patterns:
        include_res = [re.compile(p, re.IGNORECASE) for p in include_patterns]
        result = [c for c in result if any(p.search(c.url) for p in include_res)]

    if exclude_patterns:
        exclude_res = [re.compile(p, re.IGNORECASE) for p in exclude_patterns]
        result = [c for c in result if not any(p.search(c.url) for p in exclude_res)]

    return result
