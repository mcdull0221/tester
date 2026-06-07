"""Phase 4 — Calicat MCP connector (real + stub).

Calicat MCP Server: https://www.calicat.cn/mcp
Tools: Get Design Data, Get Requirement Card Data, Create Requirement Cards

The real connector uses the MCP SDK (streamable HTTP) to talk to Calicat's
MCP server. The stub connector returns deterministic synthetic requirement data
for testing.

Authentication: Calicat uses an access token passed via the MCP protocol.
The token is set via CALICAT_ACCESS_TOKEN env var.
"""

from __future__ import annotations

import json
import os
from typing import Optional

from loguru import logger

from src.mcp_connectors.base_connector import (
    BaseMCPConnector,
    MCPDesignData,
    MCPDesignNode,
    MCPProject,
    MCPRequirementData,
)


# ═══════════════════════════════════════════════════════════════════════════════
# Real CalicatConnector
# ═══════════════════════════════════════════════════════════════════════════════

class CalicatConnector(BaseMCPConnector):
    """Real Calicat MCP connector via Streamable HTTP.

    Talks to https://www.calicat.cn/mcp using the mcp SDK.
    Requires CALICAT_ACCESS_TOKEN environment variable.

    Usage:
        connector = CalicatConnector()
        connector.connect()
        reqs = connector.fetch_requirement_data("project-id")
        connector.disconnect()
    """

    _SERVER_URL = "https://www.calicat.cn/mcp"

    def __init__(self, access_token: Optional[str] = None):
        self._access_token = access_token or os.getenv("CALICAT_ACCESS_TOKEN", "")
        self._connected = False

    @property
    def name(self) -> str:
        return "calicat"

    def connect(self) -> None:
        if self._connected:
            return
        if not self._access_token:
            raise RuntimeError(
                "CALICAT_ACCESS_TOKEN is not set. "
                "Set the environment variable or pass access_token= to the constructor."
            )
        self._connected = True
        logger.info("[CalicatConnector] Connected (token verified)")

    def disconnect(self) -> None:
        self._connected = False
        logger.info("[CalicatConnector] Disconnected")

    def is_connected(self) -> bool:
        return self._connected

    def list_projects(self) -> list[MCPProject]:
        self._ensure_connected()

        # Calicat's MCP tools don't include a direct "list projects" —
        # try Get Design Data with no project filter, or return empty.
        logger.warning(
            "[CalicatConnector] Calicat MCP may not support listing all projects. "
            "Returning empty list. Use a known project_id with fetch_requirement_data()."
        )
        return []

    def fetch_design_data(self, project_id: str) -> MCPDesignData:
        """Fetch design data from Calicat.

        Calls "Get Design Data" tool. Returns MCPDesignData with parsed nodes.

        Args:
            project_id: Calicat project identifier.

        Returns:
            MCPDesignData with node tree.
        """
        self._ensure_connected()
        logger.info(f"[CalicatConnector] Fetching design data for: {project_id}")

        result = self._call_tool("Get Design Data", {"projectId": project_id})
        return self._parse_design_data(project_id, result)

    def fetch_requirement_data(self, project_id: str) -> list[MCPRequirementData]:
        """Fetch requirement cards from Calicat.

        Calls "Get Requirement Card Data" tool.

        Args:
            project_id: Calicat project identifier.

        Returns:
            List of MCPRequirementData with structured requirements.
        """
        self._ensure_connected()
        logger.info(f"[CalicatConnector] Fetching requirements for: {project_id}")

        result = self._call_tool("Get Requirement Card Data", {"projectId": project_id})
        return self._parse_requirement_data(project_id, result)

    # ── Internal ────────────────────────────────────────────────────

    def _ensure_connected(self) -> None:
        if not self._connected:
            raise ConnectionError(
                "[CalicatConnector] Not connected. Call connect() first."
            )

    def _call_tool(self, tool_name: str, arguments: dict) -> dict:
        """Call a Calicat MCP tool synchronously via _run_async bridge."""

        async def _inner():
            from mcp.client.streamable_http import streamablehttp_client
            from mcp import ClientSession

            headers = {}
            if self._access_token:
                headers["Authorization"] = f"Bearer {self._access_token}"

            async with streamablehttp_client(
                self._SERVER_URL,
                headers=headers,
                timeout=60,
            ) as (read, write, _):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(tool_name, arguments)
                    return result

        mcp_result = self._run_async(_inner())

        # Parse CallToolResult → dict
        if hasattr(mcp_result, 'content') and mcp_result.content:
            for item in mcp_result.content:
                if hasattr(item, 'text') and item.text:
                    try:
                        return json.loads(item.text)
                    except (json.JSONDecodeError, TypeError):
                        return {"raw_text": item.text}
        return {}

    def _parse_design_data(self, project_id: str, raw: dict) -> MCPDesignData:
        """Parse Calicat design data response into MCPDesignData."""
        file_name = raw.get("fileName", raw.get("name", project_id))

        nodes: tuple[MCPDesignNode, ...] = ()
        raw_nodes = raw.get("nodes", raw.get("elements", []))
        if raw_nodes:
            nodes = tuple(self._parse_node(n) for n in raw_nodes)

        return MCPDesignData(
            project_id=project_id,
            file_name=file_name,
            nodes=nodes,
            metadata={"source": "calicat_mcp"},
        )

    def _parse_node(self, raw: dict) -> MCPDesignNode:
        """Recursively parse a Calicat design node."""
        children_raw = raw.get("children", raw.get("elements", []))
        children = tuple(self._parse_node(c) for c in children_raw) if children_raw else ()

        return MCPDesignNode(
            node_id=raw.get("id", ""),
            name=raw.get("name", "Unnamed"),
            node_type=raw.get("type", "UNKNOWN"),
            children=children,
            properties=raw.get("properties", {}),
            metadata={k: v for k, v in raw.items()
                      if k not in ("id", "name", "type", "children", "elements", "properties")},
        )

    def _parse_requirement_data(
        self, project_id: str, raw: dict
    ) -> list[MCPRequirementData]:
        """Parse Calicat requirement card response into MCPRequirementData list."""
        requirements: list[MCPRequirementData] = []

        cards = raw.get("cards", raw.get("requirements", raw.get("data", [])))
        if isinstance(cards, dict):
            cards = list(cards.values())
        if not isinstance(cards, list):
            return requirements

        for card in cards:
            if not isinstance(card, dict):
                continue

            req = MCPRequirementData(
                project_id=project_id,
                requirement_id=card.get("id", card.get("requirementId", "")),
                title=card.get("title", card.get("name", "Untitled")),
                description=card.get("description", card.get("content", "")),
                acceptance_criteria=card.get("acceptanceCriteria", card.get("criteria", [])),
                metadata={
                    k: v for k, v in card.items()
                    if k not in ("id", "requirementId", "title", "name",
                                 "description", "content", "acceptanceCriteria", "criteria")
                },
            )
            requirements.append(req)

        return requirements


# ═══════════════════════════════════════════════════════════════════════════════
# Stub CalicatConnector
# ═══════════════════════════════════════════════════════════════════════════════

class StubCalicatConnector(BaseMCPConnector):
    """Stub Calicat connector — returns deterministic synthetic requirement data.

    Provides 3 synthetic requirement cards (REQ-001, REQ-002, REQ-003)
    with realistic Chinese-language content. No network calls, no API key.

    Follows the StubEmbeddingProvider / StubFigmaConnector stub pattern.
    """

    @property
    def name(self) -> str:
        return "calicat"

    def connect(self) -> None:
        logger.info("[StubCalicatConnector] Connected (stub — no network calls)")

    def disconnect(self) -> None:
        logger.info("[StubCalicatConnector] Disconnected")

    def is_connected(self) -> bool:
        return True

    def list_projects(self) -> list[MCPProject]:
        return [
            MCPProject(
                project_id="stub-ecommerce",
                name="电商平台",
                description="B2C 电商平台需求 — 用户端核心功能",
                source="calicat",
                metadata={"workspace": "产品需求", "version": "v2.1"},
            ),
        ]

    def fetch_design_data(self, project_id: str) -> MCPDesignData:
        """Calicat primarily provides requirements, not design. Returns empty."""
        return MCPDesignData(
            project_id=project_id,
            file_name=f"{project_id}.design",
            metadata={"note": "Calicat is a requirement platform, not a design platform"},
        )

    def fetch_requirement_data(self, project_id: str) -> list[MCPRequirementData]:
        if "ecommerce" in project_id.lower() or project_id == "stub-ecommerce":
            return self._ecommerce_requirements()
        return self._generic_requirements(project_id)

    # ── Synthetic Requirement Data ─────────────────────────────────

    def _ecommerce_requirements(self) -> list[MCPRequirementData]:
        """3 synthetic e-commerce requirements with acceptance criteria."""
        return [
            MCPRequirementData(
                project_id="stub-ecommerce",
                requirement_id="REQ-001",
                title="用户登录功能",
                description=(
                    "用户可以通过手机号+验证码或邮箱+密码两种方式登录系统。\n\n"
                    "登录成功后跳转到首页，登录失败显示对应错误提示。\n"
                    "支持'记住密码'功能，7天内免登录。\n\n"
                    "安全要求：连续5次登录失败后锁定账户30分钟。"
                ),
                acceptance_criteria=[
                    "输入正确的手机号和验证码，点击登录，成功跳转到首页",
                    "输入正确的邮箱和密码，点击登录，成功跳转到首页",
                    "输入错误的密码，显示'用户名或密码错误'提示",
                    "点击'忘记密码'链接，跳转到密码重置页面",
                    "连续5次登录失败，账户被锁定，显示'账户已锁定，请30分钟后重试'",
                    "勾选'记住密码'，关闭浏览器后重新打开，自动登录",
                ],
                metadata={"priority": "P0", "status": "已完成", "module": "用户中心"},
            ),
            MCPRequirementData(
                project_id="stub-ecommerce",
                requirement_id="REQ-002",
                title="商品搜索与筛选",
                description=(
                    "用户可以在搜索框输入关键词搜索商品，支持模糊匹配。\n"
                    "搜索结果页支持按价格、销量、评分排序，支持按品类、品牌、价格区间筛选。\n\n"
                    "搜索历史保存最近10条记录，支持一键清除。"
                ),
                acceptance_criteria=[
                    "在搜索框输入'手机'，展示包含'手机'关键词的商品列表",
                    "搜索结果按销量排序，验证排序正确",
                    "筛选价格区间100-500元，只显示该价格区间的商品",
                    "筛选品牌为'华为'，只显示华为品牌商品",
                    "点击搜索历史中的记录，自动填充搜索框并触发搜索",
                    "搜索无结果时，显示'未找到相关商品'提示和建议关键词",
                ],
                metadata={"priority": "P0", "status": "开发中", "module": "商品模块"},
            ),
            MCPRequirementData(
                project_id="stub-ecommerce",
                requirement_id="REQ-003",
                title="购物车管理",
                description=(
                    "用户可以将商品加入购物车，支持修改数量和删除商品。\n"
                    "购物车显示商品图片、名称、单价、数量小计和总价。\n"
                    "支持全选/取消全选，批量删除选中商品。\n\n"
                    "商品库存不足或下架时，购物车中对应商品标记为'失效'。"
                ),
                acceptance_criteria=[
                    "点击商品详情页的'加入购物车'，购物车图标显示数量+1",
                    "在购物车修改商品数量，小计和总价实时更新",
                    "删除购物车中的商品，该商品从列表中移除，总价更新",
                    "勾选部分商品，只显示选中商品的总价",
                    "商品库存变为0时，购物车中该商品显示'已失效'标签",
                    "点击'结算'按钮，跳转到订单确认页面",
                ],
                metadata={"priority": "P1", "status": "待开发", "module": "订单模块"},
            ),
        ]

    def _generic_requirements(self, project_id: str) -> list[MCPRequirementData]:
        """Fallback stub for unrecognized project IDs."""
        return [
            MCPRequirementData(
                project_id=project_id,
                requirement_id="REQ-STUB-001",
                title="示例需求",
                description=f"这是项目 {project_id} 的示例需求。替换为真实数据。",
                acceptance_criteria=["示例验收标准 1", "示例验收标准 2"],
                metadata={"priority": "P2", "status": "待定", "stub": True},
            ),
        ]
