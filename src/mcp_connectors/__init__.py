"""MCP Connectors — connect to design platforms (Figma, Calicat) via MCP protocol.

Phase 4: Fetches design data and requirement cards, parses them into
POKB selector bindings and RAG knowledge base chunks.

Exports:
    BaseMCPConnector — ABC for all MCP connectors
    MCPDesignData / MCPRequirementData / MCPProject / MCPResult — dataclasses
    MCPConnectorRegistry — registry (仿 ParserRegistry pattern)
    create_mcp_connector — factory with stub/real auto-detection
"""

from src.mcp_connectors.base_connector import (
    BaseMCPConnector,
    MCPConnectorRegistry,
    MCPDesignData,
    MCPDesignNode,
    MCPProject,
    MCPRequirementData,
    MCPResult,
    create_mcp_connector,
)

__all__ = [
    "BaseMCPConnector",
    "MCPConnectorRegistry",
    "MCPDesignData",
    "MCPDesignNode",
    "MCPProject",
    "MCPRequirementData",
    "MCPResult",
    "create_mcp_connector",
]
