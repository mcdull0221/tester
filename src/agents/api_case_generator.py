"""API 测试用例生成器 — 基于 Swagger 文档和录制数据生成接口测试用例。

支持两种生成模式：
- 单接口测试（Prompt A）：4 维度覆盖（正常参数/边界值/类型校验/必填项校验）
- 场景化测试（Prompt B）：从功能测试录制的 API 序列转化

输出格式：ApiCase 对象，对应接口测试用例模板。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml
from loguru import logger

from src.storage.api_case_model import ApiCase
from src.storage.api_case_store import ApiCaseStore

# 提示词模板缓存
_PROMPTS: dict | None = None


def _load_prompts() -> dict:
    """加载 YAML 提示词模板（单例缓存）。"""
    global _PROMPTS
    if _PROMPTS is None:
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / "api_case_generation.yaml"
        with open(prompt_path, "r", encoding="utf-8") as f:
            _PROMPTS = yaml.safe_load(f)
    return _PROMPTS


class ApiCaseGenerator:
    """API 测试用例生成器。

    Usage:
        store = ApiCaseStore()
        gen = ApiCaseGenerator(store)

        # 单接口模式：从 Swagger 文档生成
        cases = gen.from_swagger_endpoint(
            module="网点管理",
            endpoint={"method": "POST", "path": "/api/site/add", ...},
            base_url="https://api.example.com/star_tian_xuan",
        )

        # 保存
        gen.save_cases(cases, project_name="示例平台")
    """

    def __init__(self, api_case_store: ApiCaseStore):
        self._store = api_case_store
        self._llm_client = None
        self._llm_config = {}

    def _get_llm(self):
        """延迟初始化 LLM 客户端。"""
        if self._llm_client is None:
            from src.ai.llm_client import create_llm_client
            from src.utils.config import get_llm_config
            self._llm_config = get_llm_config()
            self._llm_client = create_llm_client(
                provider=self._llm_config.get("provider", "auto"),
            )
        return self._llm_client

    def _call_llm(self, system: str, user: str) -> str:
        """调用 LLM。"""
        llm = self._get_llm()
        return llm.chat(
            system=system,
            user=user,
            model=self._llm_config.get("generation_model", "deepseek-v4-pro"),
            temperature=0.2,  # 低温度保证一致性
            max_tokens=4000,
        )

    # ── 单接口生成（从 Swagger endpoint） ──

    def from_swagger_endpoint(
        self,
        module: str,
        endpoint: dict,
        base_url: str = "",
        project_name: str = "",
    ) -> list[ApiCase]:
        """从单个 Swagger endpoint 生成测试用例。

        Args:
            module: 模块名
            endpoint: SwaggerParser 解析出的 ApiEndpoint.to_dict()
            base_url: API 基地址
            project_name: 项目名称

        Returns:
            ApiCase 列表
        """
        prompts = _load_prompts()
        sys_prompt = prompts["single_endpoint"]["system"]
        user_template = prompts["single_endpoint"]["user"]

        # 填充 user prompt 模板
        method = endpoint.get("method", "GET")
        path = endpoint.get("path", "")
        summary = endpoint.get("summary", "")
        interface_name = summary or path.split("/")[-1]

        # 从 endpoint 提取参数信息
        query_params = endpoint.get("request_params", [])
        body_params = [p for p in query_params if p.get("location") == "body"]
        query_only = [p for p in query_params if p.get("location") == "query"]

        query_table = self._format_params_table(query_only)
        body_schema = self._format_body_schema(body_params)
        request_example = endpoint.get("request_body_example", "{}")
        response_example = endpoint.get("response_example", "{}")
        response_table = self._format_response_table(endpoint.get("response_params", []))

        user_prompt = user_template.format(
            interface_name=interface_name,
            method=method,
            path=path,
            summary=summary,
            module=module,
            query_params_table=query_table,
            request_body_schema=body_schema,
            request_example=request_example,
            response_example=response_example,
            response_fields_table=response_table,
            business_rules="暂无",
        )

        # 调 LLM
        logger.info(f"[ApiGen] 生成接口用例: {method} {path}")
        raw = self._call_llm(sys_prompt, user_prompt)

        # 解析
        cases = self._parse_and_build(
            raw, module, base_url, method, path, project_name,
        )

        logger.info(f"[ApiGen] {method} {path} → {len(cases)} 条用例")
        return cases

    # ── 场景化生成（从录制数据） ──

    def from_recorded_apis(
        self,
        module: str,
        recorded_apis: list[dict],
        base_url: str = "",
        ui_case_name: str = "",
        project_name: str = "",
    ) -> list[ApiCase]:
        """从录制的 API 序列生成场景化用例。"""
        prompts = _load_prompts()
        sys_prompt = prompts["scenario"]["system"]
        user_template = prompts["scenario"]["user"]

        # 格式化录制数据
        recorded_text = ""
        for i, api in enumerate(recorded_apis, 1):
            method = api.get("method", "GET")
            url = api.get("url", "")
            status = api.get("response_status", "")
            body = api.get("request_body", "")[:100]
            recorded_text += f"{i} | {method} | {url} | {body} | {status}\n"

        user_prompt = user_template.format(
            ui_case_name=ui_case_name or f"{module}功能测试",
            exec_result="通过",
            base_url=base_url,
            recorded_requests=recorded_text,
            ui_test_steps="（来自功能测试录制）",
        )

        logger.info(f"[ApiGen] 生成场景用例: {len(recorded_apis)} 条录制请求")
        raw = self._call_llm(sys_prompt, user_prompt)

        cases = self._parse_and_build(
            raw, module, base_url, "", "", project_name,
        )

        logger.info(f"[ApiGen] 场景用例 → {len(cases)} 条用例")
        return cases

    # ── 解析 LLM 输出 ──

    def _parse_and_build(
        self,
        raw: str,
        module: str,
        base_url: str,
        method: str,
        path: str,
        project_name: str = "",
    ) -> list[ApiCase]:
        """解析 LLM 输出为 ApiCase 列表。"""
        # 提取 JSON
        json_str = raw
        if "```json" in raw:
            json_str = raw.split("```json")[1].split("```")[0]
        elif "```" in raw:
            json_str = raw.split("```")[1].split("```")[0]

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError as e:
            logger.error(f"[ApiGen] JSON 解析失败: {e}")
            logger.debug(f"[ApiGen] 原始输出: {raw[:500]}")
            return []

        # 支持两种格式：纯数组 或 {cases: [...]}
        if isinstance(data, list):
            items = data
        else:
            items = data.get("cases", [])

        cases = []
        # 用例编号计数器（按模块+接口生成编号）
        case_counter = 1

        for item in items:
            # 从 LLM 输出提取字段
            test_item = item.get("test_item", f"{method} {path}")
            test_dimension = item.get("test_dimension", "")
            api_method = item.get("api_method", method or "GET")
            api_url = item.get("api_url", path or "")
            api_query_params = item.get("api_query_params", "{}")
            api_body = item.get("api_body", "{}")
            api_expected_status = item.get("api_expected_status", 200)
            expected_result = item.get("expected_result", "")
            remark = item.get("remark", "")
            api_extract = item.get("api_extract", "")

            # 生成用例编号
            module_short = module.replace("/", "_")[:10]
            case_no = f"{module_short}_{api_url.split('/')[-1]}_{case_counter:03d}"

            # 备注：合并 test_dimension 和 remark
            full_remark = f"[{test_dimension}] {remark}" if test_dimension else remark

            # 构建 ApiCase
            case = ApiCase(
                module=module,
                case_no=case_no,
                api_url=api_url,
                method=api_method.upper(),
                url_params=api_query_params,
                form_params="{}",  # LLM 暂不区分表单参数，统一放 json_params
                json_params=api_body,
                expected_status=int(api_expected_status) if api_expected_status else 200,
                expected_body=expected_result,
                remark=full_remark,
                extract_params=api_extract,
                required_params="",
                base_url=base_url,
                source_type="AI生成",
                project_name=project_name,
            )
            cases.append(case)
            case_counter += 1

        return cases

    # ── 保存 ──

    def save_cases(
        self,
        cases: list[ApiCase],
        project_name: str = "",
    ) -> list[str]:
        """保存接口用例到数据库。

        Args:
            cases: ApiCase 列表
            project_name: 项目名称（如果 case 中未设置）

        Returns:
            保存的用例 ID 列表
        """
        # 确保 project_name 一致
        for case in cases:
            if project_name and not case.project_name:
                case.project_name = project_name

        ids = self._store.insert_batch(cases)
        logger.info(f"[ApiGen] 保存 {len(ids)} 条接口用例")
        return ids

    # ── 格式化辅助 ──

    @staticmethod
    def _format_params_table(params: list[dict]) -> str:
        """格式化参数表为 Markdown 表格。"""
        if not params:
            return "无 Query 参数"
        lines = ["| 参数名 | 说明 | 类型 | 必填 |", "|--------|------|------|------|"]
        for p in params:
            name = p.get("name", "")
            desc = p.get("description", "")
            dtype = p.get("data_type", "")
            req = "是" if p.get("required") else "否"
            lines.append(f"| {name} | {desc} | {dtype} | {req} |")
        return "\n".join(lines)

    @staticmethod
    def _format_body_schema(params: list[dict]) -> str:
        """格式化请求体 schema。"""
        if not params:
            return "无请求体（GET 请求或无 body 参数）"
        lines = ["```json", "{", ]
        for p in params:
            name = p.get("name", "")
            # 跳过顶级 body 参数名（如 menuCreateRequest），只展示子字段
            if p.get("location") == "body" and not name.startswith("&"):
                continue
            desc = p.get("description", "")
            dtype = p.get("data_type", "")
            clean_name = name.replace("&emsp;&emsp;", "")
            lines.append(f'  "{clean_name}": "{dtype} // {desc}",')
        lines.append("}")
        lines.append("```")
        return "\n".join(lines)

    @staticmethod
    def _format_response_table(params: list[dict]) -> str:
        """格式化响应参数表。"""
        if not params:
            return "无响应参数说明"
        lines = ["| 字段名 | 说明 | 类型 |", "|--------|------|------|"]
        for p in params:
            name = p.get("name", "")
            desc = p.get("description", "")
            dtype = p.get("data_type", "")
            clean_name = name.replace("&emsp;&emsp;", "")
            lines.append(f"| {clean_name} | {desc} | {dtype} |")
        return "\n".join(lines)
