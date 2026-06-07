"""Base parser interface and ParsedDocument dataclass."""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class ParsedDocument:
    """Structured output of a document parser.

    All parsers convert their input into this common representation.
    Content is stored as Markdown text for downstream chunking/embedding.
    """

    doc_id: str
    doc_type: str                     # markdown | docx | pdf | html | excel | xmind
    title: str
    content: str                      # Full text content (Markdown)
    metadata: dict = field(default_factory=dict)
    # metadata keys: source_file, page_count, sheet_names, author, created_at, etc.
    sections: list[str] = field(default_factory=list)
    # Section headings extracted from document structure

    @property
    def char_count(self) -> int:
        return len(self.content)

    def to_summary(self) -> str:
        return (
            f"ParsedDocument({self.doc_id}, type={self.doc_type}, "
            f"title='{self.title[:60]}', chars={self.char_count}, "
            f"sections={len(self.sections)})"
        )


class BaseParser(ABC):
    """Abstract base for all document parsers."""

    @abstractmethod
    def parse(self, file_path: Path) -> ParsedDocument:
        """Parse a file into a ParsedDocument.

        Args:
            file_path: Path to the source file.

        Returns:
            ParsedDocument with content converted to Markdown.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file is not in the expected format.
        """
        ...

    def supports(self, file_path: Path) -> bool:
        """Check if this parser supports the given file.

        Override in subclasses for more specific checks.
        """
        return file_path.suffix.lower() in self.supported_extensions()

    @abstractmethod
    def supported_extensions(self) -> list[str]:
        """Return the list of file extensions this parser handles."""
        ...

    def _validate_file(self, file_path: Path) -> None:
        """Check that the file exists and is readable."""
        if not file_path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
        if not file_path.is_file():
            raise ValueError(f"Not a file: {file_path}")
