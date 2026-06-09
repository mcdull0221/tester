"""API 测试执行引擎 — 无浏览器，纯 HTTP 请求。

与 WebTestRunner / MidsceneRunner 共享相同的 execute_case() 接口签名，
返回 ExecutionResult，无缝集成到 ExecutionStore 和报告管道。
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx
from loguru import logger

from src.storage.case_model import ExecutionResult, StepResult, TestCase


class ApiRunner:
    """API 测试执行器。

    使用 httpx 发送 HTTP 请求，支持：
    - 步骤间变量传递（api_extract / {{variable}} 模板）
    - 状态码断言（api_expected_status）
    - 响应体断言（api_expected_body 子串匹配）
    - 无浏览器依赖，批量执行时可高并发
    """

    def __init__(
        self,
        base_url: str = "",
        default_headers: dict[str, str] | None = None,
        timeout: float = 30.0,
        verify_ssl: bool = False,
        snapshot_store=None,  # ApiStepStore | None — 用于写回响应快照
    ):
        self._base_url = base_url.rstrip("/")
        self._default_headers = default_headers or {}
        self._timeout = timeout
        self._verify_ssl = verify_ssl
        self._session_vars: dict[str, str] = {}
        self._client: httpx.Client | None = None
        self._snapshot_store = snapshot_store
        self._case_id = ""

    def execute_case(
        self, case: TestCase, session_manager=None,
        api_details: dict[int, dict] | None = None,
    ) -> ExecutionResult:
        """执行单条 API 测试用例。

        Args:
            case: 测试用例（exec_mode="api"）
            session_manager: 保持接口兼容，API 模式不使用
            api_details: {step_index: {api_method, api_url, ...}} 扩展表数据
        """
        t_start = time.time()
        logger.info(f"[API] 执行用例: [{case.case_id}] {case.test_item}")

        self._session_vars.clear()
        self._api_details = api_details or {}
        self._case_id = case.case_id

        # 解析 base_url：用例级覆盖 > 构造器默认
        base_url = case.api_base_url or self._base_url
        if not base_url:
            return ExecutionResult(
                case_id=case.case_id, result="错误",
                fail_reason="未配置 API base_url",
                duration_ms=0, runner_used="api",
            )

        # 解析认证：用例级 token > 默认 headers
        headers = dict(self._default_headers)
        if case.api_auth_token:
            headers["Authorization"] = f"Bearer {case.api_auth_token}"

        step_results: list[StepResult] = []

        try:
            with httpx.Client(
                base_url=base_url,
                headers=headers,
                timeout=self._timeout,
                verify=self._verify_ssl,
                follow_redirects=True,
            ) as client:
                self._client = client

                for step in case.test_steps:
                    sr = self._execute_step(step)
                    step_results.append(sr)
                    if sr.result == "失败":
                        break

            all_passed = all(sr.result in ("通过", "跳过") for sr in step_results)
            fail_reason = "" if all_passed else self._collect_fail_reasons(step_results)
            return ExecutionResult(
                case_id=case.case_id,
                result="通过" if all_passed else "失败",
                step_results=step_results,
                fail_reason=fail_reason,
                duration_ms=int((time.time() - t_start) * 1000),
                runner_used="api",
                actual_result=(
                    "API测试全部通过" if all_passed
                    else f"失败: {fail_reason[:200]}"
                ),
            )

        except Exception as e:
            logger.exception(f"  [API] 执行异常: {e}")
            return ExecutionResult(
                case_id=case.case_id, result="错误",
                fail_reason=f"[系统] {e}",
                duration_ms=int((time.time() - t_start) * 1000),
                runner_used="api",
            )

    # ── 步骤分发 ──

    def _execute_step(self, step: "Any") -> StepResult:
        """按 action_type 分发到具体处理器。"""
        t0 = time.time()
        at = step.action_type

        if at == "api_call":
            return self._exec_api_call(step, t0)
        elif at == "assert_status":
            return self._exec_assert_status(step, t0)
        elif at == "assert_body":
            return self._exec_assert_body(step, t0)
        elif at == "wait":
            dur = int(step.data) if step.data.isdigit() else 3
            time.sleep(dur)
            return StepResult(step=step.step, result="通过",
                              duration_ms=int((time.time() - t0) * 1000))
        else:
            logger.warning(f"  步骤{step.step}: 跳过非API动作 '{at}'")
            return StepResult(
                step=step.step, result="跳过",
                error=f"API模式不支持动作类型: {at}",
                duration_ms=int((time.time() - t0) * 1000),
            )

    # ── HTTP 请求执行 ──

    def _get_api_detail(self, step: "Any") -> dict:
        """获取步骤的 API 详情（从扩展表数据）。"""
        return self._api_details.get(step.step - 1, {})

    def _exec_api_call(self, step: "Any", t0: float) -> StepResult:
        """发送 HTTP 请求并断言。"""
        detail = self._get_api_detail(step)
        method = (detail.get("api_method") or "GET").upper()
        url = self._resolve_url(detail.get("api_url") or step.data)

        # 解析 headers / body / params（支持模板变量）
        headers = self._parse_json_field(detail.get("api_headers", ""))
        body = self._interpolate(detail.get("api_body", "")) or None
        params = self._parse_json_field(detail.get("api_query_params", ""))

        # body 自动解析：JSON 优先，否则作为 form data
        json_body = None
        data_body = None
        if body:
            try:
                json_body = json.loads(body)
            except (json.JSONDecodeError, TypeError):
                data_body = body

        try:
            response = self._client.request(
                method=method, url=url,
                headers=headers, json=json_body,
                data=data_body, params=params,
            )

            # 状态码断言
            expected_status = detail.get("api_expected_status", 0)
            if expected_status and response.status_code != expected_status:
                # 诊断分级：401/403 → 鉴权问题，其他 → 契约变更
                diag = "[鉴权]" if response.status_code in (401, 403) else "[契约]"
                return StepResult(
                    step=step.step, result="失败",
                    error=f"{diag} 状态码不匹配: 期望{expected_status}, 实际{response.status_code}",
                    duration_ms=int((time.time() - t0) * 1000),
                )

            # 响应体断言（子串匹配）
            expected_body = detail.get("api_expected_body", "")
            if expected_body:
                expected_body = self._interpolate(expected_body)
                if expected_body not in response.text:
                    return StepResult(
                        step=step.step, result="失败",
                        error=f"[数据] 响应体断言失败: 未找到 '{expected_body[:80]}'",
                        duration_ms=int((time.time() - t0) * 1000),
                    )

            # 变量提取
            extract_spec = detail.get("api_extract", "")
            if extract_spec:
                try:
                    ct = response.headers.get("content-type", "")
                    if "json" in ct:
                        self._extract_vars(response.json(), extract_spec)
                except Exception as e:
                    logger.warning(f"  变量提取失败: {e}")

            # 响应快照写入（用于契约检测）
            self._write_snapshot(step.step - 1, response)

            logger.debug(f"  OK {method} {url} -> {response.status_code} ({response.elapsed.total_seconds():.2f}s)")
            return StepResult(
                step=step.step, result="通过",
                duration_ms=int((time.time() - t0) * 1000),
            )

        except httpx.TimeoutException:
            return StepResult(
                step=step.step, result="失败",
                error=f"[连通性] 请求超时 ({self._timeout}s)",
                duration_ms=int((time.time() - t0) * 1000),
            )
        except httpx.RequestError as e:
            return StepResult(
                step=step.step, result="失败",
                error=f"[连通性] 请求错误: {type(e).__name__}: {e}",
                duration_ms=int((time.time() - t0) * 1000),
            )

    def _exec_assert_status(self, step: "Any", t0: float) -> StepResult:
        """独立的状态码断言步骤。"""
        detail = self._get_api_detail(step)
        url = self._resolve_url(detail.get("api_url") or step.data)
        method = (detail.get("api_method") or "GET").upper()
        try:
            response = self._client.request(method, url)
            expected = detail.get("api_expected_status", 0)
            if expected and response.status_code != expected:
                return StepResult(
                    step=step.step, result="失败",
                    error=f"状态码断言失败: 期望{expected}, 实际{response.status_code}",
                    duration_ms=int((time.time() - t0) * 1000),
                )
            return StepResult(step=step.step, result="通过",
                              duration_ms=int((time.time() - t0) * 1000))
        except httpx.RequestError as e:
            return StepResult(
                step=step.step, result="失败",
                error=f"请求错误: {e}",
                duration_ms=int((time.time() - t0) * 1000),
            )

    def _exec_assert_body(self, step: "Any", t0: float) -> StepResult:
        """独立的响应体断言步骤。"""
        detail = self._get_api_detail(step)
        url = self._resolve_url(detail.get("api_url") or step.data)
        method = (detail.get("api_method") or "GET").upper()
        try:
            response = self._client.request(method, url)
            expected = self._interpolate(detail.get("api_expected_body", ""))
            if expected not in response.text:
                return StepResult(
                    step=step.step, result="失败",
                    error=f"响应体断言失败: 未找到 '{expected[:80]}'",
                    duration_ms=int((time.time() - t0) * 1000),
                )
            return StepResult(step=step.step, result="通过",
                              duration_ms=int((time.time() - t0) * 1000))
        except httpx.RequestError as e:
            return StepResult(
                step=step.step, result="失败",
                error=f"请求错误: {e}",
                duration_ms=int((time.time() - t0) * 1000),
            )

    # ── 辅助方法 ──

    def _resolve_url(self, url: str) -> str:
        """URL 解析：支持模板变量替换。"""
        return self._interpolate(url)

    def _write_snapshot(self, step_index: int, response) -> None:
        """将响应快照写入 api_step_details（用于契约检测）。"""
        if not self._snapshot_store or not self._case_id:
            return
        try:
            ct = response.headers.get("content-type", "")
            if "json" in ct:
                # 提取响应结构（键名列表），而非完整内容
                data = response.json()
                schema = self._extract_schema(data)
                snapshot = json.dumps({
                    "status": response.status_code,
                    "schema": schema,
                    "sample": str(data)[:500],
                }, ensure_ascii=False)
                self._snapshot_store.update_snapshot(
                    self._case_id, step_index, snapshot,
                )
        except Exception as e:
            logger.debug(f"  快照写入跳过: {e}")

    @staticmethod
    def _extract_schema(data: Any, depth: int = 0) -> Any:
        """递归提取 JSON 结构的键名/类型骨架（用于契约对比）。"""
        if depth > 3:
            return "..."
        if isinstance(data, dict):
            return {k: ApiRunner._extract_schema(v, depth + 1) for k, v in data.items()}
        elif isinstance(data, list):
            return [ApiRunner._extract_schema(data[0], depth + 1)] if data else []
        else:
            return type(data).__name__

    def _interpolate(self, text: str) -> str:
        """替换变量占位符为 session 变量值。

        支持两种语法：${var} 和 {{var}}
        """
        def replacer(m: re.Match) -> str:
            var_name = m.group(1) or m.group(2)
            return self._session_vars.get(var_name, m.group(0))
        # 匹配 ${var} (group 1) 或 {{var}} (group 2)
        return re.sub(r"\$\{(\w+)\}|\{\{(\w+)\}\}", replacer, text)

    def _parse_json_field(self, raw: str) -> dict | None:
        """解析 JSON 字段（支持模板变量替换后解析）。"""
        if not raw:
            return None
        interpolated = self._interpolate(raw)
        try:
            result = json.loads(interpolated)
            return result if isinstance(result, dict) else None
        except (json.JSONDecodeError, TypeError):
            return None

    def _extract_vars(self, data: dict, extract_spec: str) -> None:
        """从响应中提取变量到 session_vars。

        extract_spec 格式: {"var_name": "$.data.id"}（简易 JSONPath）
        """
        try:
            spec = json.loads(extract_spec) if isinstance(extract_spec, str) else extract_spec
        except (json.JSONDecodeError, TypeError):
            return

        for var_name, json_path in spec.items():
            value = self._resolve_jsonpath(data, str(json_path))
            if value is not None:
                self._session_vars[var_name] = str(value)
                logger.debug(f"  提取变量: {var_name} = {value}")

    @staticmethod
    def _resolve_jsonpath(data: Any, path: str) -> Any:
        """简易 $.a.b.c 路径解析（无需 jsonpath 库）。"""
        if path.startswith("$."):
            path = path[2:]
        current = data
        for key in path.split("."):
            if key.isdigit() and isinstance(current, list):
                try:
                    current = current[int(key)]
                except (IndexError, ValueError):
                    return None
            elif isinstance(current, dict):
                current = current.get(key)
            else:
                return None
        return current

    @staticmethod
    def _collect_fail_reasons(step_results: list[StepResult]) -> str:
        """收集所有失败步骤的错误信息。"""
        fails = [f"步骤{s.step}: {s.error}" for s in step_results if s.result == "失败"]
        return "; ".join(fails) if fails else "未知错误"
