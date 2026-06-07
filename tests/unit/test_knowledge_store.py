"""Unit tests for KnowledgeStore — ChromaDB vector storage."""
import pytest

from src.knowledge.knowledge_store import KnowledgeStore
from src.knowledge.embedding_provider import StubEmbeddingProvider
from src.knowledge.chunker import TextChunker, TextChunk


class TestKnowledgeStoreBasic:
    """Basic CRUD operations."""

    @pytest.fixture
    def kb(self, tmp_path):
        """Create a KnowledgeStore with temp directory."""
        persist_dir = tmp_path / "chroma_test"
        embedder = StubEmbeddingProvider()
        store = KnowledgeStore(
            persist_dir=str(persist_dir),
            collection_name="test_collection",
            embedding_provider=embedder,
        )
        yield store
        store.close()

    def test_add_chunks_returns_ids(self, kb):
        chunks = [
            TextChunk(chunk_id="", doc_id="DOC-1", chunk_index=0,
                     content="Hello world"),
            TextChunk(chunk_id="", doc_id="DOC-1", chunk_index=1,
                     content="Second chunk"),
        ]
        ids = kb.add_chunks(chunks, "DOC-1")
        assert len(ids) == 2
        for cid in ids:
            assert cid.startswith("CHUNK-")

    def test_count_increments(self, kb):
        assert kb.count() == 0
        chunks = [TextChunk(chunk_id="", doc_id="DOC-X", chunk_index=0,
                           content="Test content")]
        kb.add_chunks(chunks, "DOC-X")
        assert kb.count() == 1

    def test_search_returns_results(self, kb):
        chunks = [
            TextChunk(chunk_id="", doc_id="DOC-S", chunk_index=0,
                     content="User login with password"),
        ]
        kb.add_chunks(chunks, "DOC-S")

        results = kb.search("login", top_k=5)
        assert len(results) >= 1
        assert "chunk_id" in results[0]
        assert "content" in results[0]
        assert "distance" in results[0]

    def test_search_with_where_filter(self, kb):
        chunks = [
            TextChunk(chunk_id="", doc_id="DOC-A", chunk_index=0,
                     content="Target chunk"),
        ]
        kb.add_chunks(chunks, "DOC-A")
        chunks2 = [
            TextChunk(chunk_id="", doc_id="DOC-B", chunk_index=0,
                     content="Other chunk"),
        ]
        kb.add_chunks(chunks2, "DOC-B")

        results = kb.search("chunk", top_k=5, where={"doc_id": "DOC-A"})
        assert all(r["metadata"].get("doc_id") == "DOC-A" for r in results)

    def test_delete_document(self, kb):
        chunks = [
            TextChunk(chunk_id="", doc_id="DOC-DEL", chunk_index=0,
                     content="To be deleted"),
            TextChunk(chunk_id="", doc_id="DOC-DEL", chunk_index=1,
                     content="Also deleted"),
        ]
        kb.add_chunks(chunks, "DOC-DEL")
        assert kb.count() >= 2

        deleted = kb.delete_document("DOC-DEL")
        assert deleted >= 2

    def test_get_collection_stats(self, kb):
        stats = kb.get_collection_stats()
        assert "collection_name" in stats
        assert "chunk_count" in stats
        assert "embedding_dim" in stats

    def test_empty_add(self, kb):
        ids = kb.add_chunks([], "DOC-EMPTY")
        assert ids == []

    def test_close_idempotent(self, kb):
        kb.close()
        kb.close()  # Should not raise
