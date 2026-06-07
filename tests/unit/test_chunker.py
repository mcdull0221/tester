"""Unit tests for TextChunker."""
import pytest

from src.knowledge.chunker import TextChunker, TextChunk, ChunkStrategy


class TestTextChunk:
    """TextChunk dataclass."""

    def test_creation(self):
        chunk = TextChunk(
            chunk_id="CHUNK-001", doc_id="DOC-001",
            chunk_index=0, content="Hello World",
        )
        assert chunk.chunk_id == "CHUNK-001"
        assert chunk.token_count > 0  # Auto-estimated

    def test_token_count_estimation(self):
        chunk = TextChunk(
            chunk_id="", doc_id="", chunk_index=0,
            content="A" * 500,  # 500 chars
        )
        assert chunk.token_count == 250  # Rough estimate: chars/2


class TestChunkerSemantic:
    """Semantic chunking strategy."""

    def test_splits_by_headings(self):
        chunker = TextChunker(strategy=ChunkStrategy.SEMANTIC)
        text = """# Doc

## Section 1
Content one.

## Section 2
Content two.
"""
        chunks = chunker.chunk(text, "DOC-TEST")
        assert len(chunks) >= 2

    def test_preserves_heading_context(self):
        chunker = TextChunker(strategy=ChunkStrategy.SEMANTIC)
        text = "## Login\nUser login flow.\n\n## Register\nUser registration."
        chunks = chunker.chunk(text, "DOC-X")
        assert any("Login" in c.content for c in chunks)
        assert any("Register" in c.content for c in chunks)

    def test_oversized_section_subsplit(self):
        chunker = TextChunker(chunk_size=50, chunk_overlap=10, strategy=ChunkStrategy.SEMANTIC)
        long_section = "A" * 200
        text = f"## Big Section\n{long_section}"
        chunks = chunker.chunk(text, "DOC-X")
        # Should produce multiple chunks for the oversized section
        assert len(chunks) > 1

    def test_empty_text(self):
        chunker = TextChunker(strategy=ChunkStrategy.SEMANTIC)
        chunks = chunker.chunk("", "DOC-E")
        assert len(chunks) == 0


class TestChunkerFixed:
    """Fixed-size chunking strategy."""

    def test_fixed_size_splits(self):
        chunker = TextChunker(chunk_size=100, chunk_overlap=0, strategy=ChunkStrategy.FIXED)
        text = "X" * 250
        chunks = chunker.chunk(text, "DOC-F")
        assert len(chunks) == 3  # 100, 100, 50

    def test_overlap_produces_duplicate_boundaries(self):
        chunker = TextChunker(chunk_size=100, chunk_overlap=20, strategy=ChunkStrategy.FIXED)
        text = "X" * 250
        chunks = chunker.chunk(text, "DOC-F")
        assert len(chunks) >= 3


class TestChunkerRecursive:
    """Recursive chunking strategy."""

    def test_recursive_short_text(self):
        chunker = TextChunker(strategy=ChunkStrategy.RECURSIVE)
        text = "Short text here."
        chunks = chunker.chunk(text, "DOC-R")
        assert len(chunks) == 1
        assert "Short text" in chunks[0].content

    def test_recursive_long_text(self):
        chunker = TextChunker(chunk_size=100, chunk_overlap=20, strategy=ChunkStrategy.RECURSIVE)
        text = "Hello world. " * 50
        chunks = chunker.chunk(text, "DOC-R")
        assert len(chunks) > 1

    def test_paragraph_split(self):
        chunker = TextChunker(chunk_size=30, strategy=ChunkStrategy.RECURSIVE)
        text = "Para one here.\n\nPara two there.\n\nPara three more text here."
        chunks = chunker.chunk(text, "DOC-R")
        assert len(chunks) >= 2


class TestChunkerMetadata:
    """Chunk metadata propagation."""

    def test_metadata_included(self):
        chunker = TextChunker(strategy=ChunkStrategy.SEMANTIC)
        meta = {"doc_title": "Login Spec", "project": "demo"}
        chunks = chunker.chunk("# Header\nContent.", "DOC-M", meta)
        assert len(chunks) > 0
        for c in chunks:
            assert "chunk_strategy" in c.metadata
