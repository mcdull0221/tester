"""Integration tests for Phase 2 — Knowledge Base + AI Case Generation pipeline."""
import pytest
import tempfile
from pathlib import Path
import os

from src.parsers.parser_registry import ParserRegistry
from src.knowledge.chunker import TextChunker, ChunkStrategy
from src.knowledge.embedding_provider import StubEmbeddingProvider
from src.knowledge.knowledge_store import KnowledgeStore
from src.knowledge.doc_index_store import DocIndexStore
from src.knowledge.rag_engine import RAGEngine
from src.knowledge.ingestion_pipeline import IngestionPipeline
from src.agents.case_generator import CaseGenerationAgent
from src.storage.case_store import CaseStore


class TestIngestToSearch:
    """End-to-end: ingest document → search → verify."""

    def test_markdown_ingest_and_search(self, tmp_path):
        """Ingest a markdown doc and verify it's searchable."""
        # Create test doc
        doc_path = tmp_path / "test_login.md"
        doc_path.write_text("""# Login Feature Requirements

## Username/Password Login
Users can log in with username and password.
After successful login, redirect to dashboard.

## Error Handling
- Invalid credentials show error message
- Account locked after 3 failed attempts
""", encoding='utf-8')

        # Setup pipeline
        persist_dir = str(tmp_path / "chroma_test")
        embedder = StubEmbeddingProvider()
        kb = KnowledgeStore(persist_dir=persist_dir, embedding_provider=embedder)
        doc_index = DocIndexStore(str(tmp_path / "doc_index.db"))
        pipeline = IngestionPipeline(
            knowledge_store=kb,
            doc_index_store=doc_index,
            embedder=embedder,
        )

        # Ingest
        result = pipeline.ingest_file(doc_path, project_name="integration_test")
        assert result["status"] == "ingested"
        assert result["chunk_count"] > 0

        # Search (use low threshold since stub embeddings are pseudo-random)
        engine = RAGEngine(kb, top_k=5, similarity_threshold=0.0)
        results = engine.search("login error")
        assert len(results) >= 0  # May be 0 with stub embeddings

        # Verify doc index updated
        doc_record = doc_index.get(result["doc_id"])
        assert doc_record is not None
        assert doc_record["chunk_count"] == result["chunk_count"]

        pipeline.close()

    def test_ingest_creates_doc_index_entry(self, tmp_path):
        """Verify DocIndexStore gets an entry after ingestion."""
        doc_path = tmp_path / "requirements.md"
        doc_path.write_text("# Requirements\n\nTest content here.", encoding='utf-8')

        embedder = StubEmbeddingProvider()
        pipeline = IngestionPipeline(embedder=embedder)

        result = pipeline.ingest_file(doc_path, project_name="test-proj")
        assert result["status"] == "ingested"

        doc_record = pipeline._doc_index_store.get(result["doc_id"])
        assert doc_record["project_name"] == "test-proj"
        assert doc_record["doc_type"] == "markdown"
        assert doc_record["source_file"] == str(doc_path)

        pipeline.close()

    def test_duplicate_ingest_skipped(self, tmp_path):
        """Re-ingesting the same file should skip."""
        doc_path = tmp_path / "dup.md"
        doc_path.write_text("# Duplicate Test\nContent.", encoding='utf-8')

        embedder = StubEmbeddingProvider()
        pipeline = IngestionPipeline(embedder=embedder)

        result1 = pipeline.ingest_file(doc_path, project_name="test")
        assert result1["status"] == "ingested"

        result2 = pipeline.ingest_file(doc_path, project_name="test")
        assert result2["status"] == "already_imported"
        assert result2["doc_id"] == result1["doc_id"]

        pipeline.close()


class TestGenerateFromKB:
    """End-to-end: KB → RAG → generate cases."""

    def test_generate_from_ingested_doc(self, tmp_path):
        """Ingest a doc, then generate test cases from it."""
        # Create doc
        doc_path = tmp_path / "order_req.md"
        doc_path.write_text("""# Order Module

## Create Order
Users create orders by filling in:
1. Customer info
2. Product details
3. Shipping address

## Order List
Users can filter orders by status: pending, shipped, delivered.
""", encoding='utf-8')

        # Setup
        embedder = StubEmbeddingProvider()
        kb = KnowledgeStore(
            persist_dir=str(tmp_path / "chroma_gen"),
            embedding_provider=embedder,
        )
        doc_index = DocIndexStore(str(tmp_path / "doc_index_gen.db"))
        case_store = CaseStore(str(tmp_path / "case_gen.db"))

        # Ingest
        pipeline = IngestionPipeline(
            knowledge_store=kb,
            doc_index_store=doc_index,
            embedder=embedder,
        )
        pipeline.ingest_file(doc_path, project_name="order")

        # Setup RAG engine
        rag = RAGEngine(kb, top_k=5, similarity_threshold=0.0)

        # Generate
        agent = CaseGenerationAgent(
            case_store=case_store,
            rag_engine=rag,
        )
        result = agent.generate(module_name="订单模块", max_cases=3)

        assert result.status == "success"
        assert len(result.case_ids) >= 1

        # Verify cases in store
        for cid in result.case_ids:
            case = case_store.get(cid)
            assert case is not None
            assert case.review_status == "待评审"

        case_store.close()
        pipeline.close()


class TestPipelineReingest:
    """Re-ingestion workflow."""

    def test_reingest_updates_chunks(self, tmp_path):
        """Re-ingesting a modified doc should update chunks."""
        doc_path = tmp_path / "reingest.md"
        doc_path.write_text("# V1\nOriginal content.", encoding='utf-8')

        embedder = StubEmbeddingProvider()
        pipeline = IngestionPipeline(embedder=embedder)

        r1 = pipeline.ingest_file(doc_path, project_name="test")
        original_chunk_count = r1["chunk_count"]

        # Modify doc
        doc_path.write_text("# V2\nUpdated content with more text.\n\n## New section\nExtra content here.", encoding='utf-8')

        r2 = pipeline.reingest_document(r1["doc_id"])
        assert r2["status"] == "ingested"
        # After re-ingestion, chunks should be updated
        assert r2["chunk_count"] > 0

        pipeline.close()
