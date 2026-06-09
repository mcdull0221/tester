"""API 认证管理器 — 管理多平台登录和 Token 刷新。

支持不同平台的登录接口，自动管理 Token 生命周期。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

import httpx
from loguru import logger


@dataclass
class PlatformAuth:
    """单个平台的认证配置。"""
    name: str                          # 平台名（如 "示例平台"）
    login_url: str                     # 登录接口 URL
    base_url: str                      # API 基地址
    username: str = ""
    password: str = ""
    login_body: dict = field(default_factory=dict)  # 自定义登录请求体
    token_header: str = "Authorization"  # Token 放在哪个请求头
    token_prefix: str = ""             # Token 前缀（如 "Bearer "）
    # 登录响应中的字段路径
    token_field: str = "data.access_token"
    expire_field: str = "data.accessTokenExpire"


# ── 预定义平台配置 ──────────────────────────────────────

PLATFORMS: dict[str, PlatformAuth] = {
    "示例平台": PlatformAuth(
        name="示例平台",
        login_url="https://api.example.com/star_tian_xuan/sys/auth/login",
        base_url="https://api.example.com/star_tian_xuan",
        username="admin",
        password="admin",
        token_field="data.access_token",
        expire_field="data.accessTokenExpire",
    ),
    "销货宝": PlatformAuth(
        name="销货宝",
        login_url="https://api.example.com/gloriosa_superba/sys/auth/login",
        base_url="https://api.example.com/gloriosa_superba",
        username="admin",
        password="admin",
        token_field="data.access_token",
        expire_field="data.accessTokenExpire",
    ),
}


class ApiAuthManager:
    """API 认证管理器。

    Usage:
        auth = ApiAuthManager()
        token = auth.login("示例平台")
        headers = auth.get_headers("示例平台")
        # → {"Authorization": "50d5401ea94244d7962dcd7b3ed40d4f"}
    """

    def __init__(self):
        self._tokens: dict[str, str] = {}           # platform → token
        self._expire_at: dict[str, float] = {}      # platform → timestamp
        self._platforms: dict[str, PlatformAuth] = dict(PLATFORMS)

    def register_platform(self, config: PlatformAuth) -> None:
        """注册自定义平台配置。"""
        self._platforms[config.name] = config

    def get_platforms(self) -> list[str]:
        """获取已注册的平台名列表。"""
        return list(self._platforms.keys())

    def login(self, platform: str, username: str = "", password: str = "") -> str:
        """登录指定平台，返回 access_token。

        Args:
            platform: 平台名（如 "示例平台"）
            username: 覆盖默认用户名
            password: 覆盖默认密码

        Returns:
            access_token 字符串

        Raises:
            ValueError: 平台未配置
            RuntimeError: 登录失败
        """
        config = self._platforms.get(platform)
        if not config:
            raise ValueError(f"未知平台: {platform}，已注册: {list(self._platforms.keys())}")

        user = username or config.username
        pwd = password or config.password

        # 构建登录请求体
        body = config.login_body or {"username": user, "password": pwd}

        logger.info(f"[Auth] 登录 {platform}: {config.login_url}")
        try:
            with httpx.Client(timeout=15, verify=False) as client:
                resp = client.post(
                    config.login_url,
                    json=body,
                    headers={
                        "Content-Type": "application/json;charset=UTF-8",
                        "Accept": "application/json",
                    },
                )
                resp.raise_for_status()
                data = resp.json()
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"登录 HTTP 错误: {e.response.status_code} {e.response.text[:200]}")
        except Exception as e:
            raise RuntimeError(f"登录请求失败: {e}")

        # 检查业务码
        if str(data.get("code", "")) not in ("200", "0"):
            raise RuntimeError(f"登录失败: {data.get('msg', '未知错误')} (code={data.get('code')})")

        # 提取 token
        token = self._resolve_field(data, config.token_field)
        if not token:
            raise RuntimeError(f"登录响应中未找到 token (field={config.token_field})")

        self._tokens[platform] = str(token)

        # 解析过期时间
        expire_str = self._resolve_field(data, config.expire_field)
        if expire_str:
            try:
                from datetime import datetime
                dt = datetime.strptime(str(expire_str), "%Y-%m-%d %H:%M:%S")
                self._expire_at[platform] = dt.timestamp()
            except Exception:
                pass

        logger.info(f"[Auth] {platform} 登录成功, token={str(token)[:16]}...")
        return str(token)

    def get_token(self, platform: str) -> str:
        """获取平台的 access_token（如未登录或过期则自动登录）。"""
        # 检查是否需要重新登录
        token = self._tokens.get(platform)
        expire = self._expire_at.get(platform, 0)

        if not token or (expire and time.time() > expire - 300):  # 提前 5 分钟刷新
            self.login(platform)
            return self._tokens[platform]

        return token

    def get_headers(self, platform: str) -> dict[str, str]:
        """获取带鉴权的请求头。"""
        config = self._platforms.get(platform)
        if not config:
            return {}

        token = self.get_token(platform)
        headers = {}
        if config.token_prefix:
            headers[config.token_header] = f"{config.token_prefix}{token}"
        else:
            headers[config.token_header] = token
        return headers

    def get_base_url(self, platform: str) -> str:
        """获取平台的 API 基地址。"""
        config = self._platforms.get(platform)
        return config.base_url if config else ""

    @staticmethod
    def _resolve_field(data: dict, field_path: str) -> str | None:
        """从嵌套 dict 中按点号路径提取字段值。"""
        parts = field_path.split(".")
        current = data
        for part in parts:
            if isinstance(current, dict):
                current = current.get(part)
            else:
                return None
        return str(current) if current is not None else None
