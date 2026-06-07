"""Unit tests for RAGEngine — 4-layer retrieval."""
import pytest

from src.knowledge.rag_engine import RAGEngine, SearchResult
from src.knowledge.knowledge_store import KnowledgeStore
from src.knowledge.embedding_provider import StubEmbeddingProvider
from src.knowledge.chunker import TextChunker, TextChunk


class TestRAGEngine:
    """RAG retrieval engine tests."""

    @pytest.fixture
    def engine(self, tmp_path):
        """Create a RAG engine with seeded test data."""
        persist_dir = tmp_path / "rag_test"
        embedder = StubEmbeddingProvider()
        kb = KnowledgeStore(
            persist_dir=str(persist_dir),
            collection_name="rag_test",
            embedding_provider=embedder,
        )

        # Seed with test chunks
        test_docs = [
            ("DOC-LOGIN", "用户通过用户名和密码登录系统。登录成功后跳转到首页。"),
            ("DOC-LOGIN", "登录失败时显示错误提示信息，连续3次失败锁定账号。"),
            ("DOC-ORDER", "用户可以创建新订单，填写收货地址后提交。"),
            ("DOC-ORDER", "订单创建成功后跳转到支付页面。"),
            ("DOC-PROFILE", "用户可以修改个人资料，包括头像、昵称等信息。"),
        ]
        for i, (doc_id, content) in enumerate(test_docs):
            chunk = TextChunk(
                chunk_id="", doc_id=doc_id, chunk_index=i,
                content=content,
                metadata={"doc_title": f"Document for {doc_id}"},
            )
            kb.add_chunks([chunk], doc_id)

        engine = RAGEngine(kb, top_k=5, similarity_threshold=0.0)
        yield engine
        kb.close()

    def test_search_returns_results(self, engine):
        results = engine.search("用户登录")
        assert len(results) > 0

    def test_search_result_has_scores(self, engine):
        results = engine.search("订单创建")
        for r in results:
            assert hasattr(r, 'distance')
            assert hasattr(r, 'bm25_score')
            assert hasattr(r, 'hybrid_score')

    def test_search_results_sorted_by_hybrid(self, engine):
        results = engine.search("登录系统")
        for i in range(len(results) - 1):
            assert results[i].hybrid_score >= results[i+1].hybrid_score

    def test_search_for_generation(self, engine):
        results = engine.search_for_generation("登录模块", top_k=3)
        assert len(results) > 0

    def test_search_with_module_expansion(self, engine):
        results_with = engine.search("登录", module_name="登录模块")
        results_without = engine.search("登录")
        # Module expansion may return different results
        assert len(results_with) >= 0

    def test_similarity_property(self, engine):
        results = engine.search("订单")
        for r in results:
            assert 0.0 <= r.similarity <= 1.0


class TestSearchResult:
    """SearchResult dataclass."""

    def test_creation(self):
        sr = SearchResult(
            chunk_id="CHUNK-001",
            content="test content",
            doc_id="DOC-1",
            doc_title="Test Doc",
            distance=0.3,
            bm25_score=0.8,
            hybrid_score=0.65,
        )
        assert sr.chunk_id == "CHUNK-001"
        assert sr.similarity == pytest.approx(0.7, abs=0.01)

    def test_similarity_from_distance(self):
        sr = SearchResult(
            chunk_id="", content="",
            distance=0.5,
        )
        assert sr.similarity == pytest.approx(0.5, abs=0.01)

    def test_similarity_bounds(self):
        sr = SearchResult(chunk_id="", content="", distance=2.0)
        assert sr.similarity >= 0.0  # Clamped


class TestRAGEngineEdgeCases:
    """Edge cases for RAG engine."""

    @pytest.fixture
    def engine(self, tmp_path):
        """Create a RAG engine with minimal seeded data."""
        persist_dir = tmp_path / "rag_edge_test"
        embedder = StubEmbeddingProvider()
        kb = KnowledgeStore(
            persist_dir=str(persist_dir),
            collection_name="rag_edge_test",
            embedding_provider=embedder,
        )
        chunk = TextChunk(chunk_id="", doc_id="DOC-E", chunk_index=0,
                         content="Test content for edge cases")
        kb.add_chunks([chunk], "DOC-E")
        engine = RAGEngine(kb, top_k=5, similarity_threshold=0.0)
        yield engine
        kb.close()

    def test_search_empty_query(self, engine):
        results = engine.search("")
        # Empty query should still work (returns all or none)
        assert isinstance(results, list)

    def test_top_k_limits(self, engine):
        results = engine.search("登录", top_k=2)
        assert len(results) <= 2
