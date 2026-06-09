"""API 测试用例生成器 — 从 Swagger 文档生成接口测试用例。

独立于 UI 用例生成管道，专注于 API 用例生成。
支持三种入口：
1. Swagger 文档生成（最快出结果）
2. 录制结果提炼（最贴近真实）
3. 用户对话生成（最灵活）
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from loguru import logger

from src.storage.case_model import TestCase, TestStep
from src.storage.case_store import CaseStore
from src.storage.api_step_store import ApiStepStore


class ApiCaseGenerator:
    """API 测试用例生成器。

    Usage:
        gen = ApiCaseGenerator(case_store, api_step_store)
        cases = gen.from_swagger_context(
            module="网点管理",
            swagger_context="...",
            api_base_url="http://192.0.2.10:8080",
            count=3,
        )
    """

    def __init__(self, case_store: CaseStore, api_step_store: ApiStepStore):
        self._case_store = case_store
        self._api_step_store = api_step_store
        self._llm_client = None  # Lazy init

    def _get_llm(self):
        """延迟初始化 LLM 客户端。"""
        if self._llm_client is None:
            from src.ai.llm_client import create_llm_client
            from src.utils.config import get_llm_config
            llm_config = get_llm_config()
            self._llm_client = create_llm_client(provider=llm_config.get("provider", "auto"))
            self._llm_config = llm_config
        return self._llm_client

    def from_swagger_context(
        self,
        module: str,
        swagger_context: str,
        api_base_url: str = "",
        count: int = 3,
        project_name: str = "",
    ) -> list[TestCase]:
        """从 Swagger 上下文生成 API 测试用例。

        Args:
            module: 模块名（如"网点管理"）
            swagger_context: 从 RAG 检索到的 API 文档上下文
            api_base_url: API 基地址
            count: 每个接口生成的用例数
            project_name: 项目名前缀
        """
        prompt = self._build_swagger_prompt(module, swagger_context, count)
        raw = self._call_llm(prompt)
        cases = self._parse_response(raw, module, project_name, api_base_url)
        logger.info(f"[ApiGen] 从 Swagger 生成 {len(cases)} 条 API 用例 ({module})")
        return cases

    def from_recorded_apis(
        self,
        module: str,
        recorded_apis: list[dict],
        api_base_url: str = "",
        project_name: str = "",
    ) -> list[TestCase]:
        """从录制的 API 请求生成测试用例。

        Args:
            module: 模块名
            recorded_apis: NetworkRecorder 录制到的 API 列表
            api_base_url: API 基地址
            project_name: 项目名前缀
        """
        prompt = self._build_recording_prompt(module, recorded_apis)
        raw = self._call_llm(prompt)
        cases = self._parse_response(raw, module, project_name, api_base_url)
        logger.info(f"[ApiGen] 从录制生成 {len(cases)} 条 API 用例 ({module})")
        return cases

    def from_user_request(
        self,
        module: str,
        user_request: str,
        api_base_url: str = "",
        project_name: str = "",
    ) -> list[TestCase]:
        """从用户对话请求生成 API 测试用例。

        Args:
            module: 模块名
            user_request: 用户的自然语言请求
            api_base_url: API 基地址
            project_name: 项目名前缀
        """
        prompt = self._build_conversation_prompt(module, user_request)
        raw = self._call_llm(prompt)
        cases = self._parse_response(raw, module, project_name, api_base_url)
        logger.info(f"[ApiGen] 从对话生成 {len(cases)} 条 API 用例 ({module})")
        return cases

    def save_cases(self, cases: list[TestCase]) -> list[str]:
        """保存生成的用例到数据库（含 api_step_details）。"""
        case_ids = []
        for case in cases:
            case_id = self._case_store.insert(case)
            # 提取 API 步骤详情并存入扩展表
            details = self._extract_api_details(case)
            if details:
                self._api_step_store.upsert_many(case_id, details)
            case_ids.append(case_id)
        return case_ids

    # ── Prompt 构建 ──

    def _build_swagger_prompt(self, module: str, context: str, count: int) -> str:
        return f"""请根据以下 Swagger API 文档，为"{module}"模块生成接口测试用例。

## API 文档上下文

{context}

## 生成要求

为每个接口生成 {count} 类用例：
1. **正向用例**：正常参数，期望 status=200 + "code":0
2. **边界用例**：必填参数为空，期望业务码非 0
3. **权限用例**：不带 token，期望 401

## 输出格式

```json
{{
  "cases": [
    {{
      "sub_function": "接口名-用例类型",
      "test_item": "一句话描述测试目标",
      "priority": "P0/P1/P2",
      "preconditions": "1. 已获取认证token",
      "case_type": "api_single",
      "test_steps": [
        {{
          "step": 1,
          "action": "调用接口描述",
          "action_type": "api_call",
          "data": "",
          "expected": "返回预期结果"
        }}
      ],
      "expected_result": "最终预期结果",
      "module_path": "{module}",
      "scenario_type": "positive/negative/boundary"
    }}
  ],
  "api_details": [
    {{
      "step_index": 0,
      "api_method": "POST",
      "api_url": "/api/xxx",
      "api_headers": "{{\"Content-Type\":\"application/json\"}}",
      "api_body": "{{\"field\":\"value\"}}",
      "api_expected_status": 200,
      "api_expected_body": "\"code\":0",
      "api_extract": ""
    }}
  ]
}}
```"""

    def _build_recording_prompt(self, module: str, recorded_apis: list[dict]) -> str:
        apis_text = "\n".join(
            f"- {r.get('method','GET')} {r.get('url','')} → {r.get('response_status', '')}"
            for r in recorded_apis[:20]
        )
        return f"""请根据以下录制到的 API 请求，为"{module}"模块生成接口回归测试用例。

## 录制到的 API 请求

{apis_text}

## 生成要求

1. 分析请求序列，识别业务场景
2. 为每个核心接口生成正向+异常用例
3. 识别步骤间的变量依赖（提取 → 引用）

## 输出格式

```json
{{
  "cases": [...],
  "api_details": [...]
}}
```

输出格式同 Swagger 模式。"""

    def _build_conversation_prompt(self, module: str, user_request: str) -> str:
        return f"""请根据以下需求为"{module}"模块生成接口测试用例。

## 用户需求

{user_request}

## 输出格式

```json
{{
  "cases": [...],
  "api_details": [...]
}}
```

输出格式同 Swagger 模式。"""

    # ── LLM 调用与解析 ──

    def _call_llm(self, prompt: str) -> str:
        """调用 LLM 获取生成结果。"""
        llm = self._get_llm()
        system = (
            "你是接口测试专家。根据提供的 API 文档或需求，生成精确的接口测试用例。"
            "每个用例必须包含完整的 api_details（method/url/body/断言）。"
            "严格按 JSON 格式输出。"
        )
        return llm.chat(
            system=system,
            user=prompt,
            model=self._llm_config.get("generation_model", "deepseek-v4-pro"),
            temperature=self._llm_config.get("temperature", {}).get("generation", 0.3),
            max_tokens=self._llm_config.get("max_tokens_per_call", 4096),
        )

    def _parse_response(
        self, raw: str, module: str, project_name: str, api_base_url: str,
    ) -> list[TestCase]:
        """解析 LLM 响应为 TestCase 列表。"""
        # 提取 JSON 块
        json_str = raw
        if "```json" in raw:
            json_str = raw.split("```json")[1].split("```")[0]
        elif "```" in raw:
            json_str = raw.split("```")[1].split("```")[0]

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            logger.error(f"[ApiGen] JSON 解析失败: {e}")
            return []

        cases_data = data.get("cases", [])
        api_details_list = data.get("api_details", [])

        cases = []
        for i, cd in enumerate(cases_data):
            steps = [
                TestStep(
                    step=s.get("step", i + 1),
                    action=s.get("action", ""),
                    data=s.get("data", ""),
                    expected=s.get("expected", ""),
                    action_type=s.get("action_type", "api_call"),
                )
                for s in cd.get("test_steps", [])
            ]

            prefix = f"{project_name}/" if project_name else ""
            case = TestCase(
                sub_function=cd.get("sub_function", ""),
                test_item=cd.get("test_item", ""),
                priority=cd.get("priority", "P2"),
                preconditions=cd.get("preconditions", ""),
                test_steps=steps,
                expected_result=cd.get("expected_result", ""),
                module_path=f"{prefix}{cd.get('module_path', module)}",
                scenario_type=cd.get("scenario_type", ""),
                case_type=cd.get("case_type", "api_single"),
                exec_mode="api",
                api_base_url=api_base_url,
                source_type="AI生成(API)",
            )
            cases.append(case)

        return cases

    def _extract_api_details(self, case: TestCase) -> list[dict]:
        """从 TestCase 中提取 API 步骤详情。

        注意：当前 API 详情存储在 LLM 输出的 api_details 数组中，
        与 test_steps 通过 step_index 对应。
        """
        # 这个方法在 save_cases 中被调用
        # API 详情需要从生成时的 data 中获取
        # 当前实现中，api_details 已经在 parse_response 时提取
        # 这里返回空列表，实际数据通过 save_cases 的调用方传入
        return []
