"""Knowledge store — ChromaDB-backed vector storage for RAG retrieval."""
from __future__ import annotations
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional
import json

from src.knowledge.embedding_provider import BaseEmbeddingProvider, StubEmbeddingProvider


class KnowledgeStore:
    """ChromaDB-backed knowledge store for document chunks.

    Follows the platform storage pattern:
    - __init__ with auto-creating directories
    - close() cleanup
    - ID format: CHUNK-{YYYYMMDD}-{NNNN}

    Architecture note:
    POKB (SQLite) stores structured selector bindings.
    KnowledgeStore (ChromaDB) stores unstructured document chunks for RAG.
    They have independent lifecycles.
    """

    def __init__(
        self,
        persist_dir: str = "data/chroma_db",
        collection_name: str = "test_knowledge",
        embedding_provider: Optional[BaseEmbeddingProvider] = None,
    ):
        self.persist_dir = Path(persist_dir)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.collection_name = collection_name
        self._embedder = embedding_provider or StubEmbeddingProvider()
        self._client = None
        self._collection = None

        self._connect()

    def _connect(self) -> None:
        """Connect to ChromaDB persistent client."""
        try:
            import chromadb
            self._client = chromadb.PersistentClient(
                path=str(self.persist_dir),
            )
            self._collection = self._client.get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        except ImportError:
            raise ImportError(
                "chromadb is required for KnowledgeStore. "
                "Install with: pip install chromadb"
            )

    def close(self) -> None:
        """Close ChromaDB client connection."""
        self._client = None
        self._collection = None

    # ── CRUD ────────────────────────────────────────────

    def add_chunks(self, chunks: list, doc_id: str) -> list[str]:
        """Add text chunks to the vector store.

        Args:
            chunks: List of TextChunk objects (from chunker).
            doc_id: Parent document ID.

        Returns:
            List of generated chunk IDs.
        """
        if not chunks:
            return []

        texts = [c.content for c in chunks]
        embeddings = self._embedder.embed(texts)

        base_count = self.count()
        chunk_ids: list[str] = []
        metadatas: list[dict] = []
        for i, chunk in enumerate(chunks):
            cid = self._generate_chunk_id(base_count + i + 1)
            chunk_ids.append(cid)
            chunk.chunk_id = cid
            metadatas.append({
                "doc_id": doc_id,
                "chunk_index": chunk.chunk_index,
                "token_count": chunk.token_count,
                **{k: str(v)[:500] for k, v in chunk.metadata.items()},
            })

        self._collection.add(
            ids=chunk_ids,
            embeddings=embeddings,
            documents=texts,
            metadatas=metadatas,
        )

        return chunk_ids

    def search(
        self,
        query: str,
        top_k: int = 8,
        where: Optional[dict] = None,
        where_doc: Optional[dict] = None,
    ) -> list[dict]:
        """Search for chunks by vector similarity.

        Args:
            query: Natural language search query.
            top_k: Number of results to return.
            where: Metadata filter (ChromaDB where clause).
            where_doc: Document content filter.

        Returns:
            List of result dicts with keys: chunk_id, content, metadata, distance.
        """
        query_embedding = self._embedder.embed_single(query)

        results = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=where,
            where_document=where_doc,
            include=["documents", "metadatas", "distances"],
        )

        formatted: list[dict] = []
        if results["ids"] and results["ids"][0]:
            for i, cid in enumerate(results["ids"][0]):
                formatted.append({
                    "chunk_id": cid,
                    "content": results["documents"][0][i] if results["documents"] else "",
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "distance": results["distances"][0][i] if results["distances"] else 0.0,
                })

        return formatted

    def delete_document(self, doc_id: str) -> int:
        """Delete all chunks belonging to a document. Returns count deleted."""
        results = self._collection.get(
            where={"doc_id": doc_id},
            include=[],
        )
        if results["ids"]:
            self._collection.delete(ids=results["ids"])
            return len(results["ids"])
        return 0

    def count(self) -> int:
        """Return total number of chunks in the collection."""
        return self._collection.count()

    def get_collection_stats(self) -> dict:
        """Return collection statistics."""
        count = self._collection.count()
        return {
            "collection_name": self.collection_name,
            "chunk_count": count,
            "embedding_dim": self._embedder.dimension(),
            "persist_dir": str(self.persist_dir),
        }

    # ── Helpers ────────────────────────────────────────

    def _generate_chunk_id(self, seq: int) -> str:
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        return f"CHUNK-{today}-{seq:04d}"
