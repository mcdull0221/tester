"""Phase 4 — MCP sync pipeline.

Orchestrates: MCP connector fetch → parse → store.
- Figma design nodes → POKB selector bindings (source="figma_mcp")
- Calicat requirement cards → chunk → embed → KnowledgeStore chunks

Follows the IngestionPipeline pattern: optional dependency injection,
lazy initialization, close() cleanup.

Usage:
    pipeline = MCPSyncPipeline()
    result = pipeline.sync("figma", "stub-login-flow")
    print(result.to_summary())
    pipeline.close()
"""

from __future__ import annotations

from typing import Optional

from loguru import logger

from src.mcp_connectors.base_connector import (
    BaseMCPConnector,
    MCPConnectorRegistry,
    MCPDesignData,
    MCPDesignNode,
    MCPRequirementData,
    MCPResult,
    create_mcp_connector,
)
from src.mcp_connectors.figma_connector import _infer_selector_from_node


class MCPSyncPipeline:
    """MCP → POKB + KnowledgeStore sync pipeline.

    Flow per connector:
    1. Connect to MCP server
    2. List projects (or use explicit project_id)
    3. Fetch design → parse nodes → infer selectors → POKB bindings
    4. Fetch requirements → format text → chunk → embed → KnowledgeStore
    5. Return MCPResult with counts and errors

    Design decisions:
    - Lazy POKB/KnowledgeStore init: only created if there's data to store
    - Stub-compatible: works identically with stub and real connectors
    - Error-tolerant: per-item errors collected in MCPResult.errors
    - source field: "figma_mcp" / "calicat_mcp" for POKB origin tracking

    Usage:
        pipeline = MCPSyncPipeline()
        result = pipeline.sync("figma", "stub-login-flow")
        result = pipeline.sync("calicat", "stub-ecommerce")
        pipeline.close()
    """

    def __init__(
        self,
        connector_registry: Optional[MCPConnectorRegistry] = None,
        pokb: object = None,          # PageObjectKB instance (lazy if None)
        knowledge_store: object = None,  # KnowledgeStore instance (lazy if None)
        auto_connect: bool = True,
    ):
        self._registry = connector_registry or MCPConnectorRegistry()
        self._pokb = pokb
        self._knowledge_store = knowledge_store
        self._auto_connect = auto_connect
        self._owns_pokb = pokb is None
        self._owns_knowledge_store = knowledge_store is None

    def sync(
        self,
        connector_name: str,
        project_id: str,
        *,
        pokb_only: bool = False,
        kb_only: bool = False,
    ) -> MCPResult:
        """Sync a single project from an MCP connector.

        Args:
            connector_name: 'figma' or 'calicat'.
            project_id: Project/file identifier on the platform.
            pokb_only: Only sync design→POKB, skip requirement→KB.
            kb_only: Only sync requirement→KB, skip design→POKB.

        Returns:
            MCPResult with counts of what was stored.
        """
        connector = self._registry.get(connector_name)
        if connector is None:
            raise ValueError(
                f"Unknown connector: '{connector_name}'. "
                f"Available: {self._registry.list_names()}"
            )

        errors: list[str] = []
        design_data: list[MCPDesignData] = []
        requirement_data: list[MCPRequirementData] = []
        pokb_count = 0
        kb_count = 0

        # Connect
        if self._auto_connect and not connector.is_connected():
            try:
                connector.connect()
            except Exception as e:
                logger.error(f"Failed to connect to {connector_name}: {e}")
                return MCPResult(
                    connector_name=connector_name,
                    project_id=project_id,
                    errors=(f"Connection failed: {e}",),
                )

        # ── Fetch Design Data → POKB ────────────────────────────
        if not kb_only:
            try:
                design = connector.fetch_design_data(project_id)
                design_data.append(design)

                if not design.is_empty:
                    pokb_count += self._sync_design_to_pokb(connector.name, design)
            except Exception as e:
                msg = f"Design fetch failed: {e}"
                logger.warning(f"[MCPSyncPipeline] {msg}")
                errors.append(msg)

        # ── Fetch Requirement Data → KnowledgeStore ─────────────
        if not pokb_only:
            try:
                reqs = connector.fetch_requirement_data(project_id)
                requirement_data.extend(reqs)

                if reqs:
                    kb_count += self._sync_requirements_to_kb(connector.name, reqs)
            except Exception as e:
                msg = f"Requirement fetch failed: {e}"
                logger.warning(f"[MCPSyncPipeline] {msg}")
                errors.append(msg)

        # Disconnect
        if self._auto_connect:
            try:
                connector.disconnect()
            except Exception:
                pass

        return MCPResult(
            connector_name=connector_name,
            project_id=project_id,
            design_data=tuple(design_data),
            requirement_data=tuple(requirement_data),
            pokb_bindings_count=pokb_count,
            knowledge_chunks_count=kb_count,
            errors=tuple(errors),
        )

    def sync_all(self, project_id: str) -> list[MCPResult]:
        """Sync all registered connectors for a given project.

        Returns one MCPResult per connector.
        """
        results: list[MCPResult] = []
        for name in self._registry.list_names():
            result = self.sync(name, project_id)
            results.append(result)
            logger.info(result.to_summary())
        return results

    def close(self) -> None:
        """Close owned stores and disconnect all connectors."""
        for name in self._registry.list_names():
            conn = self._registry.get(name)
            if conn and conn.is_connected():
                try:
                    conn.disconnect()
                except Exception:
                    pass

    # ── Design → POKB ──────────────────────────────────────────

    def _sync_design_to_pokb(self, source: str, design: MCPDesignData) -> int:
        """Parse Figma/Calicat design nodes into POKB selector bindings.

        Strategy:
        1. Find all COMPONENT and INSTANCE nodes
        2. Infer a CSS/data selector for each
        3. Insert into POKB with source="figma_mcp" or "calicat_mcp"

        Returns:
            Number of POKB bindings created.
        """
        pokb = self._get_pokb()
        if pokb is None:
            logger.debug("[MCPSyncPipeline] POKB not available, skipping design sync")
            return 0

        components = design.find_components()
        if not components:
            return 0

        source_label = f"{source}_mcp"
        count = 0

        for component in components:
            selector = _infer_selector_from_node(component)
            if not selector or selector in ("div", "span", "hr"):
                # Skip generic fallbacks — they aren't useful
                continue

            try:
                pokb.insert(
                    page_url="",  # Design data has no URL — fill in later
                    page_name=design.file_name,
                    element_name=component.name,
                    element_type=component.node_type,
                    primary_selector=selector,
                    source=source_label,
                    remark=f"Auto-generated from {source} MCP design: {component.node_id}",
                )
                count += 1
                logger.debug(
                    f"[MCPSyncPipeline] POKB: {component.name} → {selector}"
                )
            except Exception as e:
                logger.warning(f"[MCPSyncPipeline] POKB insert failed for {component.name}: {e}")

        logger.info(
            f"[MCPSyncPipeline] Synced {count} design components to POKB "
            f"(source={source_label})"
        )
        return count

    # ── Requirements → KnowledgeStore ───────────────────────────

    def _sync_requirements_to_kb(
        self, source: str, requirements: list[MCPRequirementData]
    ) -> int:
        """Convert requirement cards into KnowledgeStore chunks.

        Strategy:
        1. Format each requirement as structured Markdown
        2. Chunk with TextChunker (semantic strategy)
        3. Embed and store in KnowledgeStore
        4. Include requirement_id in metadata for Layer-1 hard filter retrieval

        Returns:
            Number of knowledge chunks created.
        """
        kb = self._get_knowledge_store()
        if kb is None:
            logger.debug("[MCPSyncPipeline] KnowledgeStore not available, skipping KB sync")
            return 0

        total_chunks = 0
        for req in requirements:
            # Format as structured Markdown for optimal chunking
            markdown = self._requirement_to_markdown(req, source)

            # Chunk the markdown
            from src.knowledge.chunker import TextChunk
            chunks = self._chunk_text(markdown, req.requirement_id, req.title)

            if not chunks:
                continue

            # Store in KnowledgeStore
            try:
                chunk_ids = kb.add_chunks(chunks, doc_id=req.requirement_id)
                total_chunks += len(chunk_ids)
                logger.debug(
                    f"[MCPSyncPipeline] KB: {req.requirement_id} → {len(chunk_ids)} chunks"
                )
            except Exception as e:
                logger.warning(
                    f"[MCPSyncPipeline] KB store failed for {req.requirement_id}: {e}"
                )

        logger.info(
            f"[MCPSyncPipeline] Synced {total_chunks} chunks from "
            f"{len(requirements)} requirements to KnowledgeStore (source={source})"
        )
        return total_chunks

    @staticmethod
    def _requirement_to_markdown(req: MCPRequirementData, source: str) -> str:
        """Convert a requirement card to structured Markdown.

        The Markdown format is optimized for semantic chunking:
        - requirement_id as heading → chunk boundary
        - each acceptance criterion as list item → preserved in one chunk
        """
        lines = [
            f"# {req.title}",
            f"",
            f"**需求ID**: {req.requirement_id}",
            f"**来源**: {source}_mcp",
            f"**项目**: {req.project_id}",
        ]

        # Include metadata fields if present
        meta = req.metadata
        if meta.get("priority"):
            lines.append(f"**优先级**: {meta['priority']}")
        if meta.get("status"):
            lines.append(f"**状态**: {meta['status']}")
        if meta.get("module"):
            lines.append(f"**模块**: {meta['module']}")

        lines.append("")

        if req.description:
            lines.append("## 需求描述")
            lines.append("")
            lines.append(req.description)
            lines.append("")

        if req.acceptance_criteria:
            lines.append("## 验收标准")
            lines.append("")
            for i, criterion in enumerate(req.acceptance_criteria, 1):
                lines.append(f"{i}. {criterion}")
            lines.append("")

        return "\n".join(lines)

    def _chunk_text(
        self, text: str, doc_id: str, doc_title: str
    ) -> list:
        """Chunk requirement text using the TextChunker.

        Args:
            text: Full Markdown text.
            doc_id: Requirement ID for metadata.
            doc_title: Requirement title for metadata.

        Returns:
            List of TextChunk objects.
        """
        from src.knowledge.chunker import TextChunker, ChunkStrategy, TextChunk

        chunker = TextChunker(
            chunk_size=800,
            chunk_overlap=100,
            strategy=ChunkStrategy.SEMANTIC,
        )

        chunks = chunker.chunk(text, doc_id=doc_id)

        # Enrich metadata for layer-1 requirement_id filtering
        for chunk in chunks:
            chunk.metadata["doc_title"] = doc_title
            chunk.metadata["source"] = "mcp_sync"
            chunk.metadata["requirement_id"] = doc_id

        return chunks

    # ── Lazy Store Access ──────────────────────────────────────

    def _get_pokb(self):
        """Lazy-init POKB if not provided."""
        if self._pokb is None:
            try:
                from src.drivers.pokb import PageObjectKB
                self._pokb = PageObjectKB()
                self._owns_pokb = True
            except ImportError:
                logger.warning("PageObjectKB not importable")
                return None
            except Exception as e:
                logger.warning(f"Failed to init POKB: {e}")
                return None
        return self._pokb

    def _get_knowledge_store(self):
        """Lazy-init KnowledgeStore if not provided."""
        if self._knowledge_store is None:
            try:
                from src.knowledge.knowledge_store import KnowledgeStore
                from src.knowledge.embedding_provider import create_embedding_provider
                embedder = create_embedding_provider()
                self._knowledge_store = KnowledgeStore(embedding_provider=embedder)
                self._owns_knowledge_store = True
            except ImportError:
                logger.warning("KnowledgeStore not importable")
                return None
            except Exception as e:
                logger.warning(f"Failed to init KnowledgeStore: {e}")
                return None
        return self._knowledge_store
