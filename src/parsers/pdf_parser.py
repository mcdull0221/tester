"""PDF document parser."""
from __future__ import annotations
from pathlib import Path

from src.parsers.base_parser import BaseParser, ParsedDocument


class PdfParser(BaseParser):
    """Parse .pdf files using pypdf, converting to Markdown text."""

    def supported_extensions(self) -> list[str]:
        return [".pdf"]

    def parse(self, file_path: Path) -> ParsedDocument:
        self._validate_file(file_path)
        try:
            from pypdf import PdfReader
        except ImportError:
            raise ImportError(
                "pypdf is required for PDF parsing. "
                "Install with: pip install pypdf"
            )

        reader = PdfReader(str(file_path))

        metadata: dict = {
            "source_file": str(file_path),
            "page_count": len(reader.pages),
        }
        if reader.metadata:
            meta = reader.metadata
            if meta.title:
                metadata["title"] = str(meta.title)
            if meta.author:
                metadata["author"] = str(meta.author)

        title = metadata.get("title", file_path.stem)
        sections: list[str] = []
        lines: list[str] = []

        for i, page in enumerate(reader.pages):
            text = page.extract_text()
            if text:
                lines.append(f"\n## 第 {i+1} 页\n")
                lines.append(text.strip())

        content = "\n".join(lines)
        doc_id = f"DOC-{file_path.stem}"

        return ParsedDocument(
            doc_id=doc_id,
            doc_type="pdf",
            title=title,
            content=content,
            metadata=metadata,
            sections=sections,
        )
