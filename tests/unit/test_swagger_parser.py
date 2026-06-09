"""单元测试：SwaggerMarkdownParser"""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

import pytest

from src.parsers.swagger_parser import (
    ApiEndpoint,
    ApiParam,
    ApiSpec,
    SwaggerMarkdownParser,
)


# ──────────────────────────────────────────────────────────
# 测试夹具
# ──────────────────────────────────────────────────────────

SAMPLE_ORIGINAL_MD = textwrap.dedent("""\
    # API

    **简介**:API
    **HOST**:http://192.0.2.10:8080
    **Version**:3.x

    [TOC]

    # 阿里云OSS

    ## 获取OSS STS Token

    **接口地址**:`/api/oss/sts`

    **请求方式**:`GET`

    **请求数据类型**:`application/x-www-form-urlencoded`

    **响应数据类型**:`*/*`

    **接口描述**:<p>获取OSS STS Token</p>

    **请求参数**:

    | 参数名称 | 参数说明 | 请求类型    | 是否必须 | 数据类型 | schema |
    | -------- | -------- | ----- | -------- | -------- | ------ |
    |bucketCode||query|true|string||

    **响应状态**:

    | 状态码 | 说明 | schema |
    | -------- | -------- | ----- |
    |200|OK|ResultOssStsResponse|

    **响应参数**:

    | 参数名称 | 参数说明 | 类型 | schema |
    | -------- | -------- | ----- |----- |
    |code||integer(int32)|integer(int32)|
    |message||string||
    |data||OssStsResponse|OssStsResponse|
    |&emsp;&emsp;accessKeyId|STS 临时 AccessKey ID|string||

    **响应示例**:
    ```javascript
    {
        "code": 0,
        "message": "",
        "data": {
            "accessKeyId": "",
            "accessKeySecret": ""
        }
    }
    ```
""")

SAMPLE_PREPROCESSED_MD = textwrap.dedent("""\
    # 菜单管理

    ## GET /api/platform/menu-manage 获取菜单列表

    **请求参数**:
    | 参数名称 | 参数说明 | 请求类型 | 是否必须 | 数据类型 | schema |
    | --- | --- | --- | --- | --- | --- |
    | appId | 应用ID | query | true | integer | |

    **响应示例**:
    ```json
    {"code": 0, "data": []}
    ```
""")


@pytest.fixture
def parser() -> SwaggerMarkdownParser:
    return SwaggerMarkdownParser()


@pytest.fixture
def sample_file(tmp_path: Path) -> Path:
    f = tmp_path / "test_api.md"
    f.write_text(SAMPLE_ORIGINAL_MD, encoding="utf-8")
    return f


@pytest.fixture
def preprocessed_file(tmp_path: Path) -> Path:
    f = tmp_path / "test_preprocessed.md"
    f.write_text(SAMPLE_PREPROCESSED_MD, encoding="utf-8")
    return f


# ──────────────────────────────────────────────────────────
# ApiEndpoint / ApiSpec 序列化测试
# ──────────────────────────────────────────────────────────

class TestApiEndpoint:
    def test_to_dict_roundtrip(self):
        ep = ApiEndpoint(
            method="POST", path="/api/test",
            summary="测试接口", group="测试模块",
            request_params=[
                ApiParam(name="id", location="query", required=True, data_type="integer"),
            ],
            response_example='{"code":0}',
            host="http://localhost",
        )
        d = ep.to_dict()
        ep2 = ApiEndpoint.from_dict(d)
        assert ep2.method == "POST"
        assert ep2.path == "/api/test"
        assert len(ep2.request_params) == 1
        assert ep2.request_params[0].required is True

    def test_empty_endpoint_roundtrip(self):
        ep = ApiEndpoint()
        d = ep.to_dict()
        ep2 = ApiEndpoint.from_dict(d)
        assert ep2.method == ""


class TestApiSpec:
    def test_to_json_from_json(self):
        spec = ApiSpec(
            title="Test API", host="http://localhost",
            endpoints=[
                ApiEndpoint(method="GET", path="/ping", summary="健康检查"),
                ApiEndpoint(method="POST", path="/data", summary="提交数据"),
            ],
        )
        json_str = spec.to_json()
        spec2 = ApiSpec.from_json(json_str)
        assert spec2.title == "Test API"
        assert len(spec2.endpoints) == 2
        assert spec2.endpoints[0].method == "GET"


# ──────────────────────────────────────────────────────────
# 格式 1：原始 Swagger 导出解析
# ──────────────────────────────────────────────────────────

class TestOriginalFormat:
    def test_parse_host(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        assert spec.host == "http://192.0.2.10:8080"

    def test_parse_version(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        assert spec.version == "3.x"

    def test_parse_endpoint_count(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        assert len(spec.endpoints) == 1

    def test_parse_endpoint_method(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        ep = spec.endpoints[0]
        assert ep.method == "GET"
        assert ep.path == "/api/oss/sts"

    def test_parse_endpoint_group(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        assert spec.endpoints[0].group == "阿里云OSS"

    def test_parse_request_params(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        params = spec.endpoints[0].request_params
        assert len(params) == 1
        assert params[0].name == "bucketCode"
        assert params[0].location == "query"
        assert params[0].required is True

    def test_parse_response_params(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        resp = spec.endpoints[0].response_params
        assert len(resp) >= 2
        names = [p.name for p in resp]
        assert "code" in names
        assert "accessKeyId" in names

    def test_parse_response_status(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        assert spec.endpoints[0].response_status == 200

    def test_parse_response_example(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        example = spec.endpoints[0].response_example
        assert '"code": 0' in example

    def test_parse_summary(self, parser, sample_file):
        spec = parser.parse_endpoints(sample_file)
        assert "获取OSS STS Token" in spec.endpoints[0].summary


# ──────────────────────────────────────────────────────────
# 格式 2：预处理 Markdown 解析
# ──────────────────────────────────────────────────────────

class TestPreprocessedFormat:
    def test_parse_endpoint(self, parser, preprocessed_file):
        spec = parser.parse_endpoints(preprocessed_file)
        assert len(spec.endpoints) == 1
        ep = spec.endpoints[0]
        assert ep.method == "GET"
        assert ep.path == "/api/platform/menu-manage"
        assert ep.group == "菜单管理"


# ──────────────────────────────────────────────────────────
# BaseParser 接口（Parsinto ParsedDocument）
# ──────────────────────────────────────────────────────────

class TestBaseParserInterface:
    def test_parse_returns_parsed_document(self, parser, sample_file):
        doc = parser.parse(sample_file)
        assert doc.doc_type == "swagger_api"
        assert doc.title == "test_api"
        assert doc.char_count > 0
        assert "阿里云OSS" in doc.sections or "接口" in doc.metadata.get("groups", [])

    def test_metadata_contains_host(self, parser, sample_file):
        doc = parser.parse(sample_file)
        assert doc.metadata["host"] == "http://192.0.2.10:8080"
        assert doc.metadata["endpoint_count"] == 1

    def test_supported_extensions(self, parser):
        assert ".md" in parser.supported_extensions()


# ──────────────────────────────────────────────────────────
# supports() 检测
# ──────────────────────────────────────────────────────────

class TestSupports:
    def test_supports_swagger_md(self, parser, sample_file):
        assert parser.supports(sample_file) is True

    def test_rejects_regular_md(self, parser, tmp_path):
        f = tmp_path / "regular.md"
        f.write_text("# Hello World\n\nThis is a regular markdown file.\n", encoding="utf-8")
        assert parser.supports(f) is False

    def test_rejects_non_md(self, parser, tmp_path):
        f = tmp_path / "data.txt"
        f.write_text("not a markdown file", encoding="utf-8")
        assert parser.supports(f) is False


# ──────────────────────────────────────────────────────────
# 边界情况
# ──────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_missing_file(self, parser, tmp_path):
        with pytest.raises(FileNotFoundError):
            parser.parse(tmp_path / "nonexistent.md")

    def test_empty_file(self, parser, tmp_path):
        f = tmp_path / "empty.md"
        f.write_text("", encoding="utf-8")
        spec = parser.parse_endpoints(f)
        assert len(spec.endpoints) == 0

    def test_no_endpoints_found(self, parser, tmp_path):
        f = tmp_path / "no_endpoints.md"
        f.write_text("# Just a title\n\nSome content without API endpoints.\n", encoding="utf-8")
        spec = parser.parse_endpoints(f)
        assert len(spec.endpoints) == 0
