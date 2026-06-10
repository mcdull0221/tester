"""Swagger-Markdown API 文档解析器。

解析从 Swagger UI 导出的 Markdown 格式 API 文档，
输出结构化 ApiEndpoint 对象 + 用于 RAG 的 ParsedDocument。

支持两种 Markdown 格式：
1. 原始 Swagger 导出（docs/销货宝/接口/ 目录下的文件）
2. 预处理的 API Markdown（data/rag_swagger_api.md）
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from loguru import logger

from src.parsers.base_parser import BaseParser, ParsedDocument


# ──────────────────────────────────────────────────────────
# 数据结构
# ──────────────────────────────────────────────────────────

@dataclass
class ApiParam:
    """单个请求参数。"""
    name: str
    description: str = ""
    location: str = ""       # query | path | body | header | cookie
    required: bool = False
    data_type: str = ""
    schema: str = ""


@dataclass
class ApiEndpoint:
    """一个 API 端点的完整描述。"""
    method: str = ""                            # GET/POST/PUT/DELETE/PATCH
    path: str = ""                              # /api/oss/sts
    summary: str = ""                           # 接口描述
    group: str = ""                             # 模块分组（# 标题）
    request_content_type: str = ""              # application/json, form-urlencoded...
    request_params: list[ApiParam] = field(default_factory=list)
    request_body_example: str = ""              # 请求示例 JSON
    response_status: int = 200
    response_params: list[ApiParam] = field(default_factory=list)
    response_example: str = ""                  # 响应示例 JSON
    host: str = ""

    def to_dict(self) -> dict:
        return {
            "method": self.method,
            "path": self.path,
            "summary": self.summary,
            "group": self.group,
            "request_content_type": self.request_content_type,
            "request_params": [
                {"name": p.name, "description": p.description,
                 "location": p.location, "required": p.required,
                 "data_type": p.data_type, "schema": p.schema}
                for p in self.request_params
            ],
            "request_body_example": self.request_body_example,
            "response_status": self.response_status,
            "response_params": [
                {"name": p.name, "description": p.description,
                 "data_type": p.data_type, "schema": p.schema}
                for p in self.response_params
            ],
            "response_example": self.response_example,
            "host": self.host,
        }

    @classmethod
    def from_dict(cls, d: dict) -> ApiEndpoint:
        return cls(
            method=d.get("method", ""),
            path=d.get("path", ""),
            summary=d.get("summary", ""),
            group=d.get("group", ""),
            request_content_type=d.get("request_content_type", ""),
            request_params=[ApiParam(**p) for p in d.get("request_params", [])],
            request_body_example=d.get("request_body_example", ""),
            response_status=d.get("response_status", 200),
            response_params=[ApiParam(**p) for p in d.get("response_params", [])],
            response_example=d.get("response_example", ""),
            host=d.get("host", ""),
        )


@dataclass
class ApiSpec:
    """解析后的 API 规格文档。"""
    title: str = ""
    host: str = ""
    version: str = ""
    endpoints: list[ApiEndpoint] = field(default_factory=list)
    source_file: str = ""

    def to_dict(self) -> dict:
        return {
            "title": self.title,
            "host": self.host,
            "version": self.version,
            "endpoints": [e.to_dict() for e in self.endpoints],
            "source_file": self.source_file,
        }

    @classmethod
    def from_dict(cls, d: dict) -> ApiSpec:
        return cls(
            title=d.get("title", ""),
            host=d.get("host", ""),
            version=d.get("version", ""),
            endpoints=[ApiEndpoint.from_dict(e) for e in d.get("endpoints", [])],
            source_file=d.get("source_file", ""),
        )

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    @classmethod
    def from_json(cls, text: str) -> ApiSpec:
        return cls.from_dict(json.loads(text))


# ──────────────────────────────────────────────────────────
# 正则模式（按顺序编译，避免重复编译）
# ──────────────────────────────────────────────────────────

_RE_HOST = re.compile(r"\*\*HOST\*\*\s*:\s*(.+)")
_RE_VERSION = re.compile(r"\*\*Version\*\*\s*:\s*(.+)")
_RE_GROUP = re.compile(r"^#\s+(.+)$", re.MULTILINE)
_RE_TITLE = re.compile(r"^##\s+(.+)$", re.MULTILINE)
_RE_PATH = re.compile(r"\*\*接口地址\*\*\s*:\s*`([^`]+)`")
_RE_METHOD = re.compile(r"\*\*请求方式\*\*\s*:\s*`(\w+)`")
_RE_CONTENT_TYPE = re.compile(r"\*\*请求数据类型\*\*\s*:\s*`([^`]+)`")
_RE_DESC = re.compile(r"\*\*接口描述\*\*\s*:\s*(?:<p>)?(.*?)(?:</p>)?$", re.MULTILINE)
_RE_PARAM_TABLE_HEADER = re.compile(r"\|\s*参数名称\s*\|.*?(?:请求类型|类型)\s*\|")
_RE_PARAM_ROW = re.compile(
    r"\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*(true|false)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|"
)
_RE_NESTED_PARAM_ROW = re.compile(
    r"\|\s*&emsp;&emsp;([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|"
)
_RE_RESP_STATUS = re.compile(r"\|\s*(\d{3})\s*\|")
_RE_RESP_PARAM_ROW = re.compile(
    r"\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|"
)
_RE_CODE_BLOCK = re.compile(r"```(?:javascript|json)\s*\n(.*?)\n```", re.DOTALL)


# ──────────────────────────────────────────────────────────
# 解析器
# ──────────────────────────────────────────────────────────

class SwaggerMarkdownParser(BaseParser):
    """解析 Swagger 导出的 Markdown API 文档。

    实现 BaseParser 以集成到 IngestionPipeline，
    同时提供 parse_endpoints() 返回结构化 ApiEndpoint 列表。
    """

    def supported_extensions(self) -> list[str]:
        return [".md"]

    def supports(self, file_path: Path) -> bool:
        """检查文件是否是 Swagger 格式的 API 文档（而非普通 Markdown）。"""
        if file_path.suffix.lower() != ".md":
            return False
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                head = f.read(2000)
            # 原始 Swagger 导出格式
            if re.search(r"\*\*接口地址\*\*.*`/", head):
                return True
            # 预处理格式
            if re.search(r"METHOD\s+\w+\s+/", head):
                return True
            # widdershins 格式：## GET/POST 接口名 + METHOD /path
            if re.search(r"^##\s+(GET|POST|PUT|DELETE|PATCH)\s+", head, re.MULTILINE):
                if re.search(r"^(?:GET|POST|PUT|DELETE|PATCH)\s+/\S+", head, re.MULTILINE):
                    return True
            return False
        except Exception:
            return False

    def parse(self, file_path: Path) -> ParsedDocument:
        """解析为 ParsedDocument（供 RAG 入库使用）。"""
        self._validate_file(file_path)
        spec = self._parse_file(file_path)
        sections = list(dict.fromkeys(
            e.group for e in spec.endpoints if e.group
        ))
        content = self._spec_to_markdown(spec)
        return ParsedDocument(
            doc_id="",
            doc_type="swagger_api",
            title=spec.title or file_path.stem,
            content=content,
            metadata={
                "source_file": str(file_path),
                "host": spec.host,
                "version": spec.version,
                "endpoint_count": len(spec.endpoints),
                "groups": sections,
            },
            sections=sections,
        )

    # ── 结构化解析（供 ApiRunner / AI 用例生成使用）──

    def parse_endpoints(self, file_path: Path) -> ApiSpec:
        """解析 API 文档，返回结构化 ApiSpec。"""
        return self._parse_file(file_path)

    def _parse_file(self, file_path: Path) -> ApiSpec:
        """主解析入口。"""
        with open(file_path, "r", encoding="utf-8") as f:
            text = f.read()

        host = self._extract(text, _RE_HOST, "http://localhost")

        # 从 Base URLs 中提取 host
        if host == "http://localhost":
            base_url_match = re.search(r"Base URLs?:\s*\n\s*\*\s*<a[^>]*href=\"([^\"]+)\"", text)
            if base_url_match:
                host = base_url_match.group(1).rstrip("/")

        version = self._extract(text, _RE_VERSION, "")
        title = file_path.stem

        # 尝试多种格式
        endpoints = self._parse_original_format(text, host)
        if not endpoints:
            endpoints = self._parse_widdershins_format(text, host)
            if endpoints:
                logger.info(f"[swagger] 使用 widdershins 格式解析到 {len(endpoints)} 个端点")
        if not endpoints:
            endpoints = self._parse_preprocessed_format(text, host)
            if endpoints:
                logger.info(f"[swagger] 使用预处理格式解析到 {len(endpoints)} 个端点")

        logger.info(f"[swagger] 从 {file_path.name} 解析到 {len(endpoints)} 个端点 (host={host})")
        return ApiSpec(
            title=title, host=host, version=version,
            endpoints=endpoints, source_file=str(file_path),
        )

    # ── 格式 2.5：widdershins 生成的 Swagger Markdown ──

    def _parse_widdershins_format(self, text: str, host: str) -> list[ApiEndpoint]:
        """解析 widdershins 生成的 API 文档格式。

        格式特征：
        - ## POST 接口名称
        - POST /path/to/endpoint
        - ### 请求参数
        - ### 返回结果
        """
        endpoints: list[ApiEndpoint] = []
        current_group = ""

        # 按一级标题分割
        sections = re.split(r"(?=^#\s+)", text, flags=re.MULTILINE)

        for section in sections:
            # 提取模块组名
            group_match = re.match(r"^#\s+(.+)$", section, re.MULTILINE)
            if group_match:
                current_group = group_match.group(1).strip()

            # 按二级标题分割端点
            ep_sections = re.split(r"(?=^##\s+)", section, flags=re.MULTILINE)

            for ep_text in ep_sections:
                ep_match = re.match(r"^##\s+(GET|POST|PUT|DELETE|PATCH)\s+(.+)$", ep_text, re.MULTILINE)
                if not ep_match:
                    continue

                method = ep_match.group(1)
                summary = ep_match.group(2).strip()

                # 提取接口路径（下一行通常是 `METHOD /path`）
                path_match = re.search(r"^(?:GET|POST|PUT|DELETE|PATCH)\s+(/\S+)", ep_text, re.MULTILINE)
                if not path_match:
                    continue

                path = path_match.group(1)

                # 提取请求体示例
                request_example = ""
                example_match = re.search(r"> Body 请求参数\s*\n\s*```(?:json)?\s*\n(.*?)\n```", ep_text, re.DOTALL)
                if example_match:
                    request_example = example_match.group(1).strip()

                # 提取响应示例
                response_example = ""
                response_match = re.search(r"> \d+ Response\s*\n\s*```(?:json)?\s*\n(.*?)\n```", ep_text, re.DOTALL)
                if response_match:
                    response_example = response_match.group(1).strip()

                # 提取请求参数表
                request_params = self._parse_widdershins_request_params(ep_text)

                # 提取响应参数表
                response_params = self._parse_widdershins_response_params(ep_text)

                endpoints.append(ApiEndpoint(
                    method=method,
                    path=path,
                    summary=summary,
                    group=current_group,
                    request_params=request_params,
                    request_body_example=request_example,
                    response_example=response_example,
                    response_params=response_params,
                    host=host,
                ))

        return endpoints

    def _parse_widdershins_request_params(self, text: str) -> list[ApiParam]:
        """解析 widdershins 格式的请求参数表。"""
        params: list[ApiParam] = []

        # 查找 ### 请求参数 之后的表格
        params_section = re.search(r"### 请求参数\s*\n(.*?)(?=\n###|\Z)", text, re.DOTALL)
        if not params_section:
            return params

        table_text = params_section.group(1)

        # 匹配表格行（跳过表头和分隔符）
        for line in table_text.split("\n"):
            line = line.strip()
            if not line.startswith("|") or "名称" in line or "---" in line:
                continue

            cols = [c.strip() for c in line.split("|")[1:-1]]
            if len(cols) >= 5:
                params.append(ApiParam(
                    name=cols[0],
                    location=cols[1] if len(cols) > 1 else "",
                    data_type=cols[2] if len(cols) > 2 else "",
                    required=cols[3].strip().lower() in ("是", "true", "yes"),
                    description=cols[4] if len(cols) > 4 else "",
                ))

        return params

    def _parse_widdershins_response_params(self, text: str) -> list[ApiParam]:
        """解析 widdershins 格式的响应参数表。"""
        params: list[ApiParam] = []

        # 查找 ### 返回结果 之后的表格
        params_section = re.search(r"### 返回结果\s*\n(.*?)(?=\n###|\Z)", text, re.DOTALL)
        if not params_section:
            return params

        table_text = params_section.group(1)

        # 匹配表格行
        for line in table_text.split("\n"):
            line = line.strip()
            if not line.startswith("|") or "状态码" in line or "---" in line:
                continue

            cols = [c.strip() for c in line.split("|")[1:-1]]
            if len(cols) >= 2:
                params.append(ApiParam(
                    name=cols[0] if cols[0] else "status",
                    description=cols[1] if len(cols) > 1 else "",
                    data_type="object",
                ))

        return params

    # ── 格式 1：原始 Swagger 导出 ──

    def _parse_original_format(self, text: str, host: str) -> list[ApiEndpoint]:
        """解析 docs/销货宝/接口/ 下的原始 Swagger 导出格式。"""
        endpoints: list[ApiEndpoint] = []
        current_group = ""

        # 按 # 分割（一级标题 = 模块组）
        group_splits = re.split(r"(?=^# )", text, flags=re.MULTILINE)

        for group_section in group_splits:
            group_match = re.match(r"^#\s+(.+)$", group_section, re.MULTILINE)
            if group_match:
                current_group = group_match.group(1).strip()
            elif not group_section.strip():
                continue

            # 在每个组内按 ## 分割（二级标题 = 单个端点）
            endpoint_splits = re.split(r"(?=^## )", group_section, flags=re.MULTILINE)

            for ep_text in endpoint_splits:
                ep_match = re.match(r"^##\s+(.+)$", ep_text, re.MULTILINE)
                if not ep_match:
                    continue

                endpoint = self._parse_endpoint_section(
                    ep_text, ep_match.group(1).strip(), current_group, host
                )
                if endpoint:
                    endpoints.append(endpoint)

        return endpoints

    def _parse_endpoint_section(
        self, text: str, title: str, group: str, host: str,
    ) -> ApiEndpoint | None:
        """解析单个端点 section。"""
        path = self._extract(text, _RE_PATH, "")
        method = self._extract(text, _RE_METHOD, "GET").upper()
        if not path:
            return None

        content_type = self._extract(text, _RE_CONTENT_TYPE, "")
        summary = self._strip_tags(self._extract(text, _RE_DESC, title))
        if not summary:
            summary = title

        # 解析请求参数表
        request_params = self._parse_request_params(text)

        # 提取请求示例（在 **请求参数** 之前的部分）
        request_example = ""
        param_idx = text.find("**请求参数**")
        if param_idx == -1:
            param_idx = text.find("**响应状态**")
        if param_idx > 0:
            example_match = _RE_CODE_BLOCK.search(text[:param_idx])
            if example_match:
                request_example = example_match.group(1).strip()

        # 解析响应状态码
        response_status = 200
        status_match = _RE_RESP_STATUS.search(text)
        if status_match:
            response_status = int(status_match.group(1))

        # 解析响应参数表
        response_params = self._parse_response_params(text)

        # 提取响应示例（最后一个代码块）
        response_example = ""
        code_blocks = list(_RE_CODE_BLOCK.finditer(text))
        if code_blocks:
            response_example = code_blocks[-1].group(1).strip()

        return ApiEndpoint(
            method=method, path=path, summary=summary, group=group,
            request_content_type=content_type,
            request_params=request_params,
            request_body_example=request_example,
            response_status=response_status,
            response_params=response_params,
            response_example=response_example,
            host=host,
        )

    # ── 格式 2：预处理 API Markdown ──

    def _parse_preprocessed_format(self, text: str, host: str) -> list[ApiEndpoint]:
        """解析 data/rag_swagger_api.md 的预处理格式。"""
        endpoints: list[ApiEndpoint] = []
        current_group = ""

        for line in text.split("\n"):
            line_s = line.strip()

            # 一级标题 = 模块组
            if line_s.startswith("# ") and not line_s.startswith("## "):
                current_group = line_s[2:].strip()
                continue

            # 二级标题 = 端点：### GET /path
            ep_match = re.match(r"^##+\s+(GET|POST|PUT|DELETE|PATCH)\s+(/\S+)\s*(.*)$", line_s)
            if ep_match:
                method = ep_match.group(1)
                path = ep_match.group(2)
                summary = ep_match.group(3).strip()
                endpoints.append(ApiEndpoint(
                    method=method, path=path, summary=summary,
                    group=current_group, host=host,
                ))
                continue

            # 补充端点信息（最近一个端点）
            if endpoints:
                ep = endpoints[-1]
                if not ep.summary and line_s:
                    ep.summary = line_s

        return endpoints

    # ── 通用辅助 ──

    def _parse_request_params(self, text: str) -> list[ApiParam]:
        """解析请求参数表。"""
        params: list[ApiParam] = []
        params_section = self._extract_section(text, "**请求参数**")
        if not params_section:
            return params

        current_body = ""

        for line in params_section.split("\n"):
            line = line.strip()

            # 嵌套 body 参数（&emsp;&emsp;开头）
            nested = _RE_NESTED_PARAM_ROW.match(line)
            if nested and current_body:
                params.append(ApiParam(
                    name=nested.group(1).strip(),
                    description=nested.group(2).strip(),
                    location="body",
                    data_type=nested.group(3).strip(),
                    schema=nested.group(4).strip(),
                ))
                continue

            # 顶级参数行
            row = _RE_PARAM_ROW.match(line)
            if row:
                name = row.group(1).strip()
                location = row.group(3).strip()
                required = row.group(4).strip().lower() == "true"

                # 跳过分隔符行
                if name in ("参数名称", "---", "--------"):
                    continue

                param = ApiParam(
                    name=name,
                    description=row.group(2).strip(),
                    location=location,
                    required=required,
                    data_type=row.group(5).strip(),
                    schema=row.group(6).strip(),
                )
                params.append(param)

                # 记录 body 参数名（后续嵌套行归属于此）
                if location == "body":
                    current_body = name
                else:
                    current_body = ""

        return params

    def _parse_response_params(self, text: str) -> list[ApiParam]:
        """解析响应参数表（4 列格式：名称/说明/类型/schema）。"""
        params: list[ApiParam] = []
        params_section = self._extract_section(text, "**响应参数**")
        if not params_section:
            return params

        for line in params_section.split("\n"):
            line = line.strip()
            if not line or line.startswith("| --") or "参数名称" in line:
                continue

            row = _RE_RESP_PARAM_ROW.match(line)
            if row:
                name = row.group(1).strip().replace("&emsp;&emsp;", "").strip()
                if name in ("参数名称", "---", ""):
                    continue
                params.append(ApiParam(
                    name=name,
                    description=row.group(2).strip(),
                    data_type=row.group(3).strip(),
                    schema=row.group(4).strip(),
                ))

        return params

    @staticmethod
    def _extract(text: str, pattern: re.Pattern, default: str = "") -> str:
        m = pattern.search(text)
        return m.group(1).strip() if m else default

    @staticmethod
    def _extract_section(text: str, header: str) -> str:
        """提取指定 **header** 之后、下一个 **header** 之前的文本。"""
        idx = text.find(header)
        if idx == -1:
            return ""
        start = idx + len(header)
        # 找下一个 ** 开头的 section header
        next_section = re.search(r"\*\*[^*]+\*\*:", text[start:])
        if next_section:
            return text[start: start + next_section.start()]
        return text[start:]

    @staticmethod
    def _strip_tags(html: str) -> str:
        return re.sub(r"<[^>]+>", "", html).strip()

    @staticmethod
    def _spec_to_markdown(spec: ApiSpec) -> str:
        """将 ApiSpec 转为可入库的 Markdown 文本。"""
        lines = [f"# {spec.title} API 文档\n",
                 f"**HOST**: {spec.host}  \n**Version**: {spec.version}\n"]

        for ep in spec.endpoints:
            lines.append(f"\n## [{ep.method}] {ep.path}")
            lines.append(f"\n**分组**: {ep.group}")
            lines.append(f"**描述**: {ep.summary}\n")

            if ep.request_params:
                lines.append("**请求参数**:\n")
                lines.append("| 名称 | 说明 | 位置 | 必填 | 类型 |")
                lines.append("|------|------|------|------|------|")
                for p in ep.request_params:
                    req = "是" if p.required else "否"
                    lines.append(f"| {p.name} | {p.description} | {p.location} | {req} | {p.data_type} |")

            if ep.response_params:
                lines.append("\n**响应参数**:\n")
                lines.append("| 名称 | 说明 | 类型 |")
                lines.append("|------|------|------|")
                for p in ep.response_params:
                    lines.append(f"| {p.name} | {p.description} | {p.data_type} |")

            if ep.response_example:
                lines.append(f"\n**响应示例** (HTTP {ep.response_status}):\n")
                lines.append(f"```json\n{ep.response_example}\n```")

        return "\n".join(lines)
