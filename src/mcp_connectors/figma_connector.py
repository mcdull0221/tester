"""Phase 4 — Figma MCP connector (real + stub).

Figma MCP Server: https://mcp.figma.com/mcp
Tools: get_design_context, get_metadata, get_variable_defs, get_screenshot,
       get_code_connect_map, add_code_connect_map

The real connector uses the MCP SDK (streamable HTTP) to talk to Figma's MCP server.
The stub connector returns deterministic synthetic design data for testing.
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
# Shared Design Node Parsing
# ═══════════════════════════════════════════════════════════════════════════════

def _parse_figma_node(raw: dict) -> MCPDesignNode:
    """Parse a raw Figma design node dict into an MCPDesignNode tree.

    Handles recursive children conversion from Figma's get_design_context format.

    Args:
        raw: Raw node dict from Figma API (id, name, type, children, ...).

    Returns:
        MCPDesignNode with full recursive tree.
    """
    children_raw = raw.get("children", [])
    children = tuple(_parse_figma_node(c) for c in children_raw) if children_raw else ()

    # Extract key properties
    properties: dict = {}
    for key in ("fills", "strokes", "effects", "componentProperties", "variantProperties"):
        if key in raw:
            properties[key] = raw[key]

    # Metadata: everything not in the core fields
    core_fields = {"id", "name", "type", "children", "fills", "strokes",
                   "effects", "componentProperties", "variantProperties"}
    metadata = {k: v for k, v in raw.items() if k not in core_fields}

    return MCPDesignNode(
        node_id=raw.get("id", ""),
        name=raw.get("name", "Unnamed"),
        node_type=raw.get("type", "UNKNOWN"),
        children=children,
        properties=properties,
        metadata=metadata,
    )


def _infer_selector_from_node(node: MCPDesignNode) -> str:
    """Infer a CSS/data selector from a Figma design node.

    Priority:
    1. component name → [data-component="xxx"]
    2. text content for buttons/inputs → text= selector
    3. node name → [data-name="xxx"]
    4. fallback: element type → lowercase tag

    Args:
        node: A design node (typically COMPONENT or INSTANCE type).

    Returns:
        A Playwright-compatible CSS selector string.
    """
    name = node.name.strip()
    node_type = node.node_type

    # If node is a named component, use data-name
    if name and node_type in ("COMPONENT", "INSTANCE"):
        return f'[data-name="{name}"]'

    # Text nodes suggest text content selectors for their parent
    if node_type == "TEXT" and name:
        return f'text="{name}"'

    # Generic fallback: use name as test-id
    if name:
        safe_name = name.lower().replace(" ", "-").replace("_", "-")
        return f'[data-testid="{safe_name}"]'

    # Last resort: element type
    type_map = {
        "FRAME": "div",
        "TEXT": "span",
        "RECTANGLE": "div",
        "ELLIPSE": "div",
        "LINE": "hr",
    }
    return type_map.get(node_type, "div")


# ═══════════════════════════════════════════════════════════════════════════════
# Real FigmaConnector
# ═══════════════════════════════════════════════════════════════════════════════

class FigmaConnector(BaseMCPConnector):
    """Real Figma MCP connector via Streamable HTTP.

    Talks to https://mcp.figma.com/mcp using the mcp SDK.
    Requires FIGMA_ACCESS_TOKEN environment variable.

    Usage:
        connector = FigmaConnector()
        connector.connect()
        designs = connector.fetch_design_data("file-key:node-id")
        connector.disconnect()
    """

    _SERVER_URL = "https://mcp.figma.com/mcp"

    def __init__(self, access_token: Optional[str] = None):
        self._access_token = access_token or os.getenv("FIGMA_ACCESS_TOKEN", "")
        self._connected = False

    @property
    def name(self) -> str:
        return "figma"

    def connect(self) -> None:
        if self._connected:
            return
        if not self._access_token:
            raise RuntimeError(
                "FIGMA_ACCESS_TOKEN is not set. "
                "Set the environment variable or pass access_token= to the constructor."
            )
        # Connection is established per-request in _make_request()
        self._connected = True
        logger.info("[FigmaConnector] Connected (token verified)")

    def disconnect(self) -> None:
        self._connected = False
        logger.info("[FigmaConnector] Disconnected")

    def is_connected(self) -> bool:
        return self._connected

    def list_projects(self) -> list[MCPProject]:
        self._ensure_connected()

        # Figma doesn't expose a "list projects" MCP tool — files must be
        # specified by URL or key. Return a placeholder that instructs
        # the user to provide a file URL.
        logger.warning(
            "[FigmaConnector] Figma MCP does not support listing projects. "
            "Use fetch_design_data() with a Figma file URL directly."
        )
        return []

    def fetch_design_data(self, project_id: str) -> MCPDesignData:
        """Fetch design data from a Figma file.

        Args:
            project_id: Figma file key or URL (e.g. "abc123def456" or
                        "https://www.figma.com/file/abc123def456/...").

        Returns:
            MCPDesignData with parsed node tree and variables.
        """
        self._ensure_connected()
        logger.info(f"[FigmaConnector] Fetching design data for: {project_id}")

        design_context = self._call_tool("get_design_context", {"nodeId": project_id})
        metadata_raw = self._call_tool("get_metadata", {"nodeId": project_id})
        variables = self._call_tool("get_variable_defs", {"nodeId": project_id})

        return self._assemble_design_data(project_id, design_context, metadata_raw, variables)

    def fetch_requirement_data(self, project_id: str) -> list[MCPRequirementData]:
        """Figma is not a requirement platform. Returns empty list."""
        return []

    # ── Internal ────────────────────────────────────────────────────

    def _ensure_connected(self) -> None:
        if not self._connected:
            raise ConnectionError(
                "[FigmaConnector] Not connected. Call connect() first."
            )

    def _call_tool(self, tool_name: str, arguments: dict) -> dict:
        """Call a Figma MCP tool synchronously via _run_async bridge."""

        async def _inner():
            from mcp.client.streamable_http import streamablehttp_client
            from mcp import ClientSession

            headers = {"X-Figma-Token": self._access_token}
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

    def _assemble_design_data(
        self,
        project_id: str,
        design_context: dict,
        metadata_raw: dict,
        variables_raw: dict,
    ) -> MCPDesignData:
        """Assemble raw Figma MCP outputs into MCPDesignData."""
        # Extract file name
        file_name = metadata_raw.get("name", project_id)

        # Parse node tree from design_context
        nodes: tuple[MCPDesignNode, ...] = ()
        if isinstance(design_context, dict):
            # Figma get_design_context returns {"nodes": [...]}
            raw_nodes = design_context.get("nodes", [])
            if raw_nodes:
                nodes = tuple(_parse_figma_node(n) for n in raw_nodes)
            elif "id" in design_context:
                # Single node response
                nodes = (_parse_figma_node(design_context),)

        # Variables from get_variable_defs
        variables: dict = {}
        if isinstance(variables_raw, dict):
            variables = variables_raw

        # Metadata
        metadata: dict = {}
        if isinstance(metadata_raw, dict):
            metadata = {k: v for k, v in metadata_raw.items() if k != "nodes"}

        return MCPDesignData(
            project_id=project_id,
            file_name=file_name,
            nodes=nodes,
            variables=variables,
            metadata=metadata,
        )


# ═══════════════════════════════════════════════════════════════════════════════
# Stub FigmaConnector
# ═══════════════════════════════════════════════════════════════════════════════

class StubFigmaConnector(BaseMCPConnector):
    """Stub Figma connector — returns deterministic synthetic design data.

    Provides 2 synthetic files (LoginFlow, UserSettings) with realistic
    Frame/Component/Text node trees. No network calls, no API key needed.

    Follows the StubEmbeddingProvider / self_healing._llm_locate stub pattern.
    """

    @property
    def name(self) -> str:
        return "figma"

    def connect(self) -> None:
        logger.info("[StubFigmaConnector] Connected (stub — no network calls)")

    def disconnect(self) -> None:
        logger.info("[StubFigmaConnector] Disconnected")

    def is_connected(self) -> bool:
        return True

    def list_projects(self) -> list[MCPProject]:
        return [
            MCPProject(
                project_id="stub-login-flow",
                name="Login Flow",
                description="User login and registration screens",
                source="figma",
                metadata={"file_key": "stub-login-flow", "version": "1.0.0"},
            ),
            MCPProject(
                project_id="stub-user-settings",
                name="User Settings",
                description="Profile and account settings screens",
                source="figma",
                metadata={"file_key": "stub-user-settings", "version": "1.0.0"},
            ),
        ]

    def fetch_design_data(self, project_id: str) -> MCPDesignData:
        if project_id == "stub-login-flow" or "login" in project_id.lower():
            return self._login_flow_data()
        elif project_id == "stub-user-settings" or "settings" in project_id.lower():
            return self._user_settings_data()
        else:
            # Return a generic stub for unknown project IDs
            return self._generic_data(project_id)

    def fetch_requirement_data(self, project_id: str) -> list[MCPRequirementData]:
        return []

    # ── Synthetic Design Data ──────────────────────────────────────

    def _login_flow_data(self) -> MCPDesignData:
        """Synthetic Login Flow design with realistic component hierarchy."""
        nodes = (
            MCPDesignNode(
                node_id="screen-login",
                name="LoginScreen",
                node_type="FRAME",
                metadata={"width": 375, "height": 812, "platform": "iOS"},
                children=(
                    MCPDesignNode(
                        node_id="header-logo",
                        name="AppLogo",
                        node_type="COMPONENT",
                        properties={"componentName": "BrandLogo"},
                        children=(
                            MCPDesignNode(
                                node_id="logo-img", name="LogoImage",
                                node_type="RECTANGLE",
                            ),
                        ),
                    ),
                    MCPDesignNode(
                        node_id="form-login",
                        name="LoginForm",
                        node_type="FRAME",
                        children=(
                            MCPDesignNode(
                                node_id="input-username",
                                name="UsernameInput",
                                node_type="COMPONENT",
                                properties={
                                    "componentName": "TextInput",
                                    "placeholder": "请输入用户名",
                                },
                                children=(
                                    MCPDesignNode(
                                        node_id="username-label",
                                        name="用户名",
                                        node_type="TEXT",
                                    ),
                                ),
                            ),
                            MCPDesignNode(
                                node_id="input-password",
                                name="PasswordInput",
                                node_type="COMPONENT",
                                properties={
                                    "componentName": "TextInput",
                                    "placeholder": "请输入密码",
                                },
                                children=(
                                    MCPDesignNode(
                                        node_id="password-label",
                                        name="密码",
                                        node_type="TEXT",
                                    ),
                                ),
                            ),
                            MCPDesignNode(
                                node_id="btn-login",
                                name="LoginButton",
                                node_type="COMPONENT",
                                properties={
                                    "componentName": "PrimaryButton",
                                    "variantProperties": {"size": "large", "state": "default"},
                                },
                                children=(
                                    MCPDesignNode(
                                        node_id="login-btn-text",
                                        name="登录",
                                        node_type="TEXT",
                                    ),
                                ),
                            ),
                        ),
                    ),
                    MCPDesignNode(
                        node_id="link-forgot",
                        name="ForgotPasswordLink",
                        node_type="COMPONENT",
                        properties={"componentName": "TextLink"},
                        children=(
                            MCPDesignNode(
                                node_id="forgot-text",
                                name="忘记密码？",
                                node_type="TEXT",
                            ),
                        ),
                    ),
                    MCPDesignNode(
                        node_id="link-register",
                        name="RegisterLink",
                        node_type="COMPONENT",
                        properties={"componentName": "TextLink"},
                        children=(
                            MCPDesignNode(
                                node_id="register-text",
                                name="还没有账号？立即注册",
                                node_type="TEXT",
                            ),
                        ),
                    ),
                ),
            ),
        )
        return MCPDesignData(
            project_id="stub-login-flow",
            file_name="LoginFlow.fig",
            nodes=nodes,
            variables={
                "colors": {"primary": "#1890FF", "text": "#333333", "error": "#FF4D4F"},
                "typography": {"heading": {"size": 24, "weight": 600}},
            },
            metadata={"version": "1.0.0", "platform": "iOS"},
        )

    def _user_settings_data(self) -> MCPDesignData:
        """Synthetic User Settings design."""
        nodes = (
            MCPDesignNode(
                node_id="screen-settings",
                name="SettingsScreen",
                node_type="FRAME",
                metadata={"width": 375, "height": 812, "platform": "iOS"},
                children=(
                    MCPDesignNode(
                        node_id="section-profile",
                        name="ProfileSection",
                        node_type="FRAME",
                        children=(
                            MCPDesignNode(
                                node_id="avatar-component",
                                name="UserAvatar",
                                node_type="COMPONENT",
                                properties={"componentName": "Avatar"},
                            ),
                            MCPDesignNode(
                                node_id="name-display",
                                name="UserName",
                                node_type="TEXT",
                            ),
                            MCPDesignNode(
                                node_id="email-display",
                                name="UserEmail",
                                node_type="TEXT",
                            ),
                        ),
                    ),
                    MCPDesignNode(
                        node_id="section-security",
                        name="SecuritySection",
                        node_type="FRAME",
                        children=(
                            MCPDesignNode(
                                node_id="btn-change-password",
                                name="ChangePasswordButton",
                                node_type="COMPONENT",
                                properties={"componentName": "SettingsRow"},
                                children=(
                                    MCPDesignNode(
                                        node_id="cp-text",
                                        name="修改密码",
                                        node_type="TEXT",
                                    ),
                                ),
                            ),
                            MCPDesignNode(
                                node_id="toggle-biometric",
                                name="BiometricToggle",
                                node_type="COMPONENT",
                                properties={"componentName": "Switch"},
                                children=(
                                    MCPDesignNode(
                                        node_id="bio-text",
                                        name="生物识别登录",
                                        node_type="TEXT",
                                    ),
                                ),
                            ),
                        ),
                    ),
                    MCPDesignNode(
                        node_id="btn-logout",
                        name="LogoutButton",
                        node_type="COMPONENT",
                        properties={"componentName": "DangerButton"},
                        children=(
                            MCPDesignNode(
                                node_id="logout-text",
                                name="退出登录",
                                node_type="TEXT",
                            ),
                        ),
                    ),
                ),
            ),
        )
        return MCPDesignData(
            project_id="stub-user-settings",
            file_name="UserSettings.fig",
            nodes=nodes,
            variables={
                "colors": {"primary": "#1890FF", "danger": "#FF4D4F"},
            },
            metadata={"version": "1.0.0", "platform": "iOS"},
        )

    def _generic_data(self, project_id: str) -> MCPDesignData:
        """Fallback stub for unrecognized project IDs."""
        nodes = (
            MCPDesignNode(
                node_id="generic-root",
                name="Root Frame",
                node_type="FRAME",
                children=(
                    MCPDesignNode(
                        node_id="generic-component",
                        name="SampleComponent",
                        node_type="COMPONENT",
                        children=(
                            MCPDesignNode(
                                node_id="generic-text",
                                name="Sample Text",
                                node_type="TEXT",
                            ),
                        ),
                    ),
                ),
            ),
        )
        return MCPDesignData(
            project_id=project_id,
            file_name=f"{project_id}.fig",
            nodes=nodes,
            metadata={"stub": True},
        )
