"""接口测试用例数据模型。

字段完全对应"接口测试用例.xls"模板：
模块 | 用例编号 | 接口URL | 请求方式 | URL参数 | 表单参数 | JSON参数 | 预期状态码 | 预期返回内容 | 备注 | 提取参数 | 需要参数
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ApiCase:
    """接口测试用例。"""

    # ── 模板字段（对应 Excel 列） ──
    module: str = ""                        # 模块
    case_no: str = ""                       # 用例编号
    api_url: str = ""                       # 接口URL
    method: str = "GET"                     # 请求方式
    url_params: str = "{}"                  # URL参数 (JSON 字符串)
    form_params: str = "{}"                 # 表单参数 (JSON 字符串)
    json_params: str = "{}"                 # JSON参数 (JSON 字符串)
    expected_status: int = 200              # 预期状态码
    expected_body: str = ""                 # 预期返回内容
    remark: str = ""                        # 备注
    extract_params: str = ""                # 提取参数（逗号分隔）
    required_params: str = ""               # 需要参数（逗号分隔）

    # ── 扩展字段（平台管理需要） ──
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    base_url: str = ""                      # API 基地址
    source_type: str = ""                   # 来源：AI生成/API导入/手动
    project_name: str = ""                  # 项目名称
    created_at: str = field(default_factory=lambda: datetime.now().isoformat()[:19])
    updated_at: str = field(default_factory=lambda: datetime.now().isoformat()[:19])

    @property
    def full_url(self) -> str:
        """拼接完整的接口地址。"""
        if self.api_url.startswith("http"):
            return self.api_url
        base = self.base_url.rstrip("/")
        path = self.api_url.lstrip("/")
        return f"{base}/{path}"

    def to_dict(self) -> dict:
        """转为字典（用于 JSON 序列化）。"""
        return {
            "id": self.id,
            "module": self.module,
            "case_no": self.case_no,
            "api_url": self.api_url,
            "method": self.method.upper(),
            "url_params": self.url_params,
            "form_params": self.form_params,
            "json_params": self.json_params,
            "expected_status": self.expected_status,
            "expected_body": self.expected_body,
            "remark": self.remark,
            "extract_params": self.extract_params,
            "required_params": self.required_params,
            "base_url": self.base_url,
            "source_type": self.source_type,
            "project_name": self.project_name,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, d: dict) -> ApiCase:
        """从字典构造。"""
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})
