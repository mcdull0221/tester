"""Ingestion pipeline — end-to-end document ingestion into the knowledge base."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional

from src.parsers.parser_registry import ParserRegistry
from src.parsers.base_parser import ParsedDocument
from src.knowledge.chunker import TextChunker, ChunkStrategy
from src.knowledge.embedding_provider import BaseEmbeddingProvider, StubEmbeddingProvider, create_embedding_provider
from src.knowledge.knowledge_store import KnowledgeStore
from src.knowledge.doc_index_store import DocIndexStore


class IngestionPipeline:
    """End-to-end document ingestion pipeline.

    Flow: File → Parser → Chunker → Embedder → KnowledgeStore + DocIndexStore

    Usage:
        pipeline = IngestionPipeline()
        doc_id = pipeline.ingest_file(Path("docs/requirements.md"), project="demo")
    """

    def __init__(
        self,
        knowledge_store: Optional[KnowledgeStore] = None,
        doc_index_store: Optional[DocIndexStore] = None,
        embedder: Optional[BaseEmbeddingProvider] = None,
        chunk_size: int = 800,
        chunk_overlap: int = 100,
        strategy: ChunkStrategy = ChunkStrategy.SEMANTIC,
    ):
        self._parser_registry = ParserRegistry()
        self._knowledge_store = knowledge_store
        self._doc_index_store = doc_index_store
        self._embedder = embedder if embedder is not None else create_embedding_provider()
        self._chunker = TextChunker(
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            strategy=strategy,
        )
        self._owns_knowledge_store = knowledge_store is None
        self._owns_doc_index_store = doc_index_store is None

    def _ensure_stores(self) -> None:
        """Lazy-initialize stores if not provided."""
        if self._knowledge_store is None:
            self._knowledge_store = KnowledgeStore(
                embedding_provider=self._embedder,
            )
        if self._doc_index_store is None:
            self._doc_index_store = DocIndexStore()

    # ── Public API ──────────────────────────────────────

    def ingest_file(
        self,
        file_path: Path,
        project_name: str = "default",
        module_name: Optional[str] = None,
    ) -> dict:
        """Ingest a single file into the knowledge base.

        Args:
            file_path: Path to the document file.
            project_name: Project name for grouping.
            module_name: Optional module name for metadata filtering.

        Returns:
            Dict with doc_id, chunk_count, status.
        """
        self._ensure_stores()

        # Check if already imported
        existing = self._doc_index_store.get_by_source(str(file_path))
        if existing:
            return {
                "doc_id": existing["doc_id"],
                "chunk_count": existing["chunk_count"],
                "status": "already_imported",
            }

        # Step 1: Parse
        parsed: ParsedDocument = self._parser_registry.parse_file(file_path)
        parsed.metadata["project_name"] = project_name
        if module_name:
            parsed.metadata["module_name"] = module_name

        # Step 2: Chunk
        chunk_metadata = {
            "doc_title": parsed.title,
            "doc_type": parsed.doc_type,
            "project_name": project_name,
        }
        if module_name:
            chunk_metadata["module_name"] = module_name
        if parsed.sections:
            chunk_metadata["sections"] = ", ".join(parsed.sections[:10])

        chunks = self._chunker.chunk(parsed.content, parsed.doc_id, chunk_metadata)

        # Step 3: Register in doc index (before embedding, so we have a doc_id even if embedding fails)
        import json
        doc_id = self._doc_index_store.insert(
            project_name=project_name,
            doc_type=parsed.doc_type,
            doc_title=parsed.title,
            source_file=str(file_path),
            char_count=parsed.char_count,
            metadata=parsed.metadata,
        )

        # Step 4: Embed & store in KnowledgeStore
        chunk_ids = self._knowledge_store.add_chunks(chunks, doc_id)

        # Step 5: Update chunk count
        self._doc_index_store.update_chunk_count(doc_id, len(chunk_ids))

        return {
            "doc_id": doc_id,
            "chunk_count": len(chunk_ids),
            "status": "ingested",
        }

    def ingest_directory(
        self,
        directory: Path,
        project_name: str = "default",
        recursive: bool = True,
    ) -> list[dict]:
        """Ingest all supported files in a directory.

        Args:
            directory: Path to the directory.
            project_name: Project name for grouping.
            recursive: Whether to recurse into subdirectories.

        Returns:
            List of result dicts from ingest_file.
        """
        directory = Path(directory)
        if not directory.is_dir():
            raise ValueError(f"Not a directory: {directory}")

        pattern = "**/*" if recursive else "*"
        results: list[dict] = []

        for file_path in directory.glob(pattern):
            if not file_path.is_file():
                continue
            supported = self._parser_registry.get_parser(file_path)
            if supported is None:
                continue
            try:
                result = self.ingest_file(file_path, project_name=project_name)
                results.append(result)
            except Exception as e:
                results.append({
                    "doc_id": "",
                    "chunk_count": 0,
                    "status": "error",
                    "error": str(e),
                    "file": str(file_path),
                })

        return results

    def reingest_document(self, doc_id: str) -> dict:
        """Re-ingest a previously imported document (e.g., after source file updated).

        Args:
            doc_id: The document ID from DocIndexStore.

        Returns:
            Result dict from ingest_file.
        """
        self._ensure_stores()

        existing = self._doc_index_store.get(doc_id)
        if not existing:
            raise ValueError(f"Document not found in index: {doc_id}")

        source_file = existing["source_file"]
        if not source_file or not Path(source_file).exists():
            raise FileNotFoundError(f"Source file not found: {source_file}")

        # Delete old chunks and index entry
        self._knowledge_store.delete_document(doc_id)
        self._doc_index_store.delete(doc_id)

        # Re-ingest
        return self.ingest_file(
            Path(source_file),
            project_name=existing.get("project_name", "default"),
        )

    def close(self) -> None:
        """Close all stores."""
        if self._owns_knowledge_store and self._knowledge_store:
            self._knowledge_store.close()
        if self._owns_doc_index_store and self._doc_index_store:
            self._doc_index_store.close()

    def get_stats(self) -> dict:
        """Get pipeline statistics."""
        self._ensure_stores()
        kb_stats = self._knowledge_store.get_collection_stats()
        doc_count = self._doc_index_store.count()
        return {
            **kb_stats,
            "document_count": doc_count,
        }
