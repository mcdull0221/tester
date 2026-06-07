"""Phase 4 — MCP connector base abstractions.

Provides:
- Frozen dataclasses: MCPProject, MCPDesignNode, MCPDesignData,
  MCPRequirementData, MCPResult
- BaseMCPConnector ABC — 6 abstract methods + _run_async bridge
- MCPConnectorRegistry — registration-based dispatch (仿 ParserRegistry)
- create_mcp_connector — factory with env var auto-detection

Design decisions:
- asyncio.run() bridge: platform is synchronous (Playwright, SQLite) but
  MCP SDK uses async transport. _run_async() wraps coroutines safely.
- Stub-first: no tokens → deterministic synthetic data, full testability.
- source field: "figma_mcp" | "calicat_mcp" for POKB origin tracking.
"""

from __future__ import annotations

import asyncio
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Optional

from loguru import logger


# ═══════════════════════════════════════════════════════════════════════════════
# Frozen Dataclasses
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class MCPProject:
    """A project accessible through an MCP connector.

    Attributes:
        project_id: Unique project identifier (platform-specific).
        name: Human-readable project name.
        description: Optional project description.
        source: Connector name ("figma" or "calicat").
        metadata: Platform-specific extras (file_key, workspace, etc.).
    """

    project_id: str
    name: str
    description: str = ""
    source: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MCPDesignNode:
    """A single node in a design tree (recursive).

    Represents frames, components, instances, text layers, etc.
    from Figma's get_design_context output.

    Attributes:
        node_id: Platform-specific node identifier.
        name: Display name (layer name in Figma).
        node_type: Semantic type: FRAME, COMPONENT, INSTANCE, TEXT, RECTANGLE, etc.
        children: Child nodes (recursive tree).
        properties: Style/component properties (fills, strokes, variant props).
        metadata: Platform-specific extras (absoluteBoundingBox, constraints).
    """

    node_id: str
    name: str
    node_type: str = "UNKNOWN"
    children: tuple["MCPDesignNode", ...] = ()
    properties: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def flatten(self) -> list["MCPDesignNode"]:
        """Return a depth-first flattened list of this node and all descendants."""
        result = [self]
        for child in self.children:
            result.extend(child.flatten())
        return result

    def find_by_type(self, node_type: str) -> list["MCPDesignNode"]:
        """Find all descendant nodes matching the given type."""
        return [n for n in self.flatten() if n.node_type == node_type]

    def find_by_name(self, name: str, exact: bool = False) -> list["MCPDesignNode"]:
        """Find all descendant nodes matching the given name."""
        if exact:
            return [n for n in self.flatten() if n.name == name]
        return [n for n in self.flatten() if name.lower() in n.name.lower()]


@dataclass(frozen=True)
class MCPDesignData:
    """Design data fetched from a single project/file.

    Contains the full node tree plus design tokens/variables.

    Attributes:
        project_id: Source project identifier.
        file_name: Original file name (e.g. "LoginScreen.fig").
        nodes: Tuple of top-level MCPDesignNode trees.
        variables: Design variable definitions (colors, typography, spacing).
        metadata: File-level metadata (last_modified, version, etc.).
    """

    project_id: str
    file_name: str
    nodes: tuple[MCPDesignNode, ...] = ()
    variables: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def node_count(self) -> int:
        return sum(1 for _ in self.flatten())

    @property
    def is_empty(self) -> bool:
        """True if this design contains no nodes."""
        return len(self.nodes) == 0

    def flatten(self) -> list[MCPDesignNode]:
        """Return all nodes across all top-level trees."""
        result: list[MCPDesignNode] = []
        for node in self.nodes:
            result.extend(node.flatten())
        return result

    def find_components(self) -> list[MCPDesignNode]:
        """Find all component and instance nodes."""
        result: list[MCPDesignNode] = []
        for node in self.flatten():
            if node.node_type in ("COMPONENT", "INSTANCE"):
                result.append(node)
        return result


@dataclass(frozen=True)
class MCPRequirementData:
    """Requirement data fetched from a project (Calicat).

    Contains structured requirement cards with acceptance criteria.

    Attributes:
        project_id: Source project identifier.
        requirement_id: Unique requirement identifier (e.g. "REQ-001").
        title: Requirement title/summary.
        description: Detailed requirement description (Markdown).
        acceptance_criteria: Structured acceptance criteria list.
        metadata: Platform-specific extras (priority, status, assignee).
    """

    project_id: str
    requirement_id: str
    title: str
    description: str = ""
    acceptance_criteria: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MCPResult:
    """Aggregated result of an MCP sync operation.

    Captures what was fetched, parsed, and stored — plus any errors.

    Attributes:
        connector_name: Which connector produced this result.
        project_id: Project that was synced.
        design_data: List of MCPDesignData fetched (empty if none).
        requirement_data: List of MCPRequirementData fetched (empty if none).
        pokb_bindings_count: Number of selectors written to POKB.
        knowledge_chunks_count: Number of chunks written to KnowledgeStore.
        errors: Non-fatal errors encountered during sync.
    """

    connector_name: str
    project_id: str
    design_data: tuple[MCPDesignData, ...] = ()
    requirement_data: tuple[MCPRequirementData, ...] = ()
    pokb_bindings_count: int = 0
    knowledge_chunks_count: int = 0
    errors: tuple[str, ...] = ()

    @property
    def total_designs(self) -> int:
        return len(self.design_data)

    @property
    def total_requirements(self) -> int:
        return len(self.requirement_data)

    @property
    def has_errors(self) -> bool:
        return len(self.errors) > 0

    @property
    def is_empty(self) -> bool:
        return self.total_designs == 0 and self.total_requirements == 0

    def to_summary(self) -> str:
        lines = [
            f"MCPResult({self.connector_name}, project={self.project_id})",
            f"  Designs: {self.total_designs} files",
            f"  Requirements: {self.total_requirements} cards",
            f"  POKB bindings: {self.pokb_bindings_count}",
            f"  KB chunks: {self.knowledge_chunks_count}",
        ]
        if self.has_errors:
            lines.append(f"  Errors: {len(self.errors)}")
        return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
# Base ABC
# ═══════════════════════════════════════════════════════════════════════════════

class BaseMCPConnector(ABC):
    """Abstract base for all MCP connectors (Figma, Calicat, etc.).

    Each connector talks to a remote MCP server via Streamable HTTP,
    fetches design/requirement data, and returns structured dataclasses.

    Subclasses must implement all abstract methods.
    The _run_async() helper bridges async MCP SDK calls into the
    platform's synchronous execution model.

    Usage:
        connector = create_mcp_connector("figma")
        connector.connect()
        projects = connector.list_projects()
        design = connector.fetch_design_data(projects[0].project_id)
        connector.disconnect()
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique connector name ('figma', 'calicat')."""
        ...

    @abstractmethod
    def connect(self) -> None:
        """Establish connection to the MCP server.

        Must be idempotent — calling on an already-connected connector is a no-op.

        Raises:
            ConnectionError: If the server is unreachable.
            RuntimeError: If authentication fails.
        """
        ...

    @abstractmethod
    def disconnect(self) -> None:
        """Close the MCP server connection.

        Must be safe to call multiple times.
        """
        ...

    @abstractmethod
    def is_connected(self) -> bool:
        """Return True if the MCP connection is active."""
        ...

    @abstractmethod
    def list_projects(self) -> list[MCPProject]:
        """List all projects accessible through this connector.

        Returns:
            List of MCPProject objects.

        Raises:
            ConnectionError: If not connected.
        """
        ...

    @abstractmethod
    def fetch_design_data(self, project_id: str) -> MCPDesignData:
        """Fetch design node tree for a specific project/file.

        For Figma: calls get_design_context + get_metadata + get_variable_defs.
        For Calicat: calls Get Design Data.

        Args:
            project_id: Project/file identifier.

        Returns:
            MCPDesignData with full node tree and variables.

        Raises:
            ConnectionError: If not connected.
            ValueError: If project_id is invalid.
        """
        ...

    @abstractmethod
    def fetch_requirement_data(self, project_id: str) -> list[MCPRequirementData]:
        """Fetch requirement cards for a specific project.

        For Figma: returns empty list (not a requirement platform).
        For Calicat: calls Get Requirement Card Data.

        Args:
            project_id: Project identifier.

        Returns:
            List of MCPRequirementData objects.

        Raises:
            ConnectionError: If not connected.
            ValueError: If project_id is invalid.
        """
        ...

    # ── Async Bridge ──────────────────────────────────────────────

    @staticmethod
    def _run_async(coro):
        """Bridge: run an async coroutine in a synchronous context.

        Uses asyncio.run() with a fresh event loop each call.
        This is the standard pattern for calling async MCP SDK methods
        from the platform's synchronous codebase.

        Usage in subclasses:
            result = self._run_async(session.call_tool("get_design_context", {}))
        """
        try:
            loop = asyncio.get_running_loop()
            # We're already in an async context — unlikely but handle gracefully
            raise RuntimeError(
                "BaseMCPConnector._run_async() cannot be called from within "
                "a running event loop. Use 'await coro' directly instead."
            )
        except RuntimeError:
            # No running loop — safe to use asyncio.run()
            pass
        return asyncio.run(coro)


# ═══════════════════════════════════════════════════════════════════════════════
# Registry (仿 ParserRegistry pattern)
# ═══════════════════════════════════════════════════════════════════════════════

class MCPConnectorRegistry:
    """Registry for MCP connectors — registration-based dispatch.

    Follows the ParserRegistry pattern: connectors register themselves,
    and the registry dispatches by name.

    Usage:
        registry = MCPConnectorRegistry()
        registry.register("figma", FigmaConnector())
        connector = registry.get("figma")
    """

    def __init__(self):
        self._connectors: dict[str, BaseMCPConnector] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        """Register built-in connectors using the factory for stub/real auto-detection."""
        for name in ("figma", "calicat"):
            try:
                self._connectors[name] = create_mcp_connector(name)
            except ImportError as e:
                logger.debug(f"Connector '{name}' not available: {e}")

    def register(self, name: str, connector: BaseMCPConnector) -> None:
        """Register a connector by name.

        Args:
            name: Unique connector name.
            connector: BaseMCPConnector instance.
        """
        self._connectors[name] = connector
        logger.info(f"[MCPConnectorRegistry] Registered connector: {name}")

    def get(self, name: str) -> Optional[BaseMCPConnector]:
        """Get a connector by name, or None if not registered."""
        return self._connectors.get(name)

    def list_names(self) -> list[str]:
        """Return all registered connector names."""
        return list(self._connectors.keys())

    def __contains__(self, name: str) -> bool:
        return name in self._connectors

    def __len__(self) -> int:
        return len(self._connectors)


# ═══════════════════════════════════════════════════════════════════════════════
# Factory (仿 create_embedding_provider pattern)
# ═══════════════════════════════════════════════════════════════════════════════

def create_mcp_connector(name: str) -> BaseMCPConnector:
    """Factory: create an MCP connector by name.

    Auto-detects stub vs real based on environment variables:
    - FIGMA_ACCESS_TOKEN → real FigmaConnector
    - CALICAT_ACCESS_TOKEN → real CalicatConnector
    - No token → StubFigmaConnector / StubCalicatConnector

    Follows the create_embedding_provider() factory pattern.

    Args:
        name: Connector name ('figma' or 'calicat').

    Returns:
        A BaseMCPConnector instance (real or stub).

    Raises:
        ValueError: If the connector name is unknown.
    """
    if name == "figma":
        if os.getenv("FIGMA_ACCESS_TOKEN"):
            try:
                from src.mcp_connectors.figma_connector import FigmaConnector
                logger.info("Creating real FigmaConnector (FIGMA_ACCESS_TOKEN set)")
                return FigmaConnector()
            except ImportError:
                logger.warning(
                    "FigmaConnector not importable despite FIGMA_ACCESS_TOKEN. "
                    "Falling back to stub."
                )

        try:
            from src.mcp_connectors.figma_connector import StubFigmaConnector
            logger.info("Creating StubFigmaConnector (no FIGMA_ACCESS_TOKEN)")
            return StubFigmaConnector()
        except ImportError:
            raise ImportError(
                "Neither FigmaConnector nor StubFigmaConnector is available. "
                "Ensure src/mcp_connectors/figma_connector.py exists."
            )

    elif name == "calicat":
        if os.getenv("CALICAT_ACCESS_TOKEN"):
            try:
                from src.mcp_connectors.calicat_connector import CalicatConnector
                logger.info("Creating real CalicatConnector (CALICAT_ACCESS_TOKEN set)")
                return CalicatConnector()
            except ImportError:
                logger.warning(
                    "CalicatConnector not importable despite CALICAT_ACCESS_TOKEN. "
                    "Falling back to stub."
                )

        try:
            from src.mcp_connectors.calicat_connector import StubCalicatConnector
            logger.info("Creating StubCalicatConnector (no CALICAT_ACCESS_TOKEN)")
            return StubCalicatConnector()
        except ImportError:
            raise ImportError(
                "Neither CalicatConnector nor StubCalicatConnector is available. "
                "Ensure src/mcp_connectors/calicat_connector.py exists."
            )

    else:
        raise ValueError(
            f"Unknown MCP connector: '{name}'. "
            f"Supported: 'figma', 'calicat'."
        )
