"""Text chunker — split documents into embeddable chunks."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import re


class ChunkStrategy(str, Enum):
    SEMANTIC = "semantic"    # Split by headings / sections
    FIXED = "fixed"          # Fixed-size sliding window
    RECURSIVE = "recursive"  # Recursive character split with overlap


@dataclass
class TextChunk:
    """A single chunk of text ready for embedding."""

    chunk_id: str                     # CHUNK-YYYYMMDD-NNNN
    doc_id: str                       # Parent document ID
    chunk_index: int                  # Position within document (0-based)
    content: str                      # Chunk text content
    metadata: dict = field(default_factory=dict)
    # metadata keys: doc_title, section_heading, page_url, chunk_strategy
    token_count: int = 0              # Estimated token count

    def __post_init__(self) -> None:
        if self.token_count == 0:
            # Rough estimate: 1 token ≈ 2 chars for Chinese, 1 token ≈ 0.75 words for English
            self.token_count = len(self.content) // 2


class TextChunker:
    """Split parsed documents into embeddable text chunks.

    Supports three strategies:
    - semantic: Split at heading boundaries (##, ###) — best for structured docs
    - fixed: Fixed-size sliding window with overlap — best for continuous text
    - recursive: Recursive character split with overlap — best fallback
    """

    def __init__(
        self,
        chunk_size: int = 800,
        chunk_overlap: int = 100,
        strategy: ChunkStrategy = ChunkStrategy.SEMANTIC,
    ):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.strategy = strategy

    def chunk(self, text: str, doc_id: str, metadata: Optional[dict] = None) -> list[TextChunk]:
        """Split text into chunks according to the configured strategy."""
        meta = metadata or {}
        if self.strategy == ChunkStrategy.SEMANTIC:
            return self._semantic_chunk(text, doc_id, meta)
        elif self.strategy == ChunkStrategy.FIXED:
            return self._fixed_chunk(text, doc_id, meta)
        else:
            return self._recursive_chunk(text, doc_id, meta)

    def _semantic_chunk(self, text: str, doc_id: str, metadata: dict) -> list[TextChunk]:
        """Split by Markdown heading boundaries, then sub-split oversized sections."""
        if not text.strip():
            return []

        # Split at ## or ### headings
        sections = re.split(r'\n(?=#{1,6}\s)', text)

        chunks: list[TextChunk] = []
        for section in sections:
            if len(section) <= self.chunk_size:
                chunks.append(self._make_chunk(section, doc_id, len(chunks), metadata))
            else:
                # Sub-split oversized sections with recursive strategy
                sub_texts = self._split_text(section)
                for sub in sub_texts:
                    chunks.append(self._make_chunk(sub, doc_id, len(chunks), metadata))

        return chunks

    def _fixed_chunk(self, text: str, doc_id: str, metadata: dict) -> list[TextChunk]:
        """Fixed-size sliding window."""
        chunks: list[TextChunk] = []
        start = 0
        while start < len(text):
            end = min(start + self.chunk_size, len(text))
            chunks.append(self._make_chunk(text[start:end], doc_id, len(chunks), metadata))
            start += self.chunk_size - self.chunk_overlap
        return chunks

    def _recursive_chunk(self, text: str, doc_id: str, metadata: dict) -> list[TextChunk]:
        """Recursive character split."""
        texts = self._split_text(text)
        return [self._make_chunk(t, doc_id, i, metadata) for i, t in enumerate(texts)]

    def _split_text(self, text: str) -> list[str]:
        """Recursive text splitting that tries paragraph → sentence → character boundaries."""
        if len(text) <= self.chunk_size:
            return [text] if text.strip() else []

        # Try splitting by paragraphs
        separators = ["\n\n", "\n", "。", ". ", " "]
        for sep in separators:
            parts = text.split(sep)
            if len(parts) > 1:
                result: list[str] = []
                for part in parts:
                    result.extend(self._split_text(part.strip()))
                return [r for r in result if r]
        # Fallback: hard split
        return [text[i:i + self.chunk_size] for i in range(0, len(text), self.chunk_size - self.chunk_overlap)]

    def _make_chunk(self, text: str, doc_id: str, index: int, metadata: dict) -> TextChunk:
        """Create a TextChunk with auto-generated chunk_id."""
        return TextChunk(
            chunk_id="",  # Will be set by KnowledgeStore on insert
            doc_id=doc_id,
            chunk_index=index,
            content=text.strip(),
            metadata={
                **metadata,
                "chunk_strategy": self.strategy.value,
            },
        )
