"""DOCX (Microsoft Word) document parser."""
from __future__ import annotations
from pathlib import Path

from src.parsers.base_parser import BaseParser, ParsedDocument


class DocxParser(BaseParser):
    """Parse .docx files using python-docx, converting to Markdown."""

    def supported_extensions(self) -> list[str]:
        return [".docx"]

    def parse(self, file_path: Path) -> ParsedDocument:
        self._validate_file(file_path)
        try:
            from docx import Document
        except ImportError:
            raise ImportError(
                "python-docx is required for DOCX parsing. "
                "Install with: pip install python-docx"
            )

        doc = Document(str(file_path))

        # Extract metadata
        metadata = {
            "source_file": str(file_path),
            "author": doc.core_properties.author or "",
            "created_at": str(doc.core_properties.created) if doc.core_properties.created else "",
        }
        title = doc.core_properties.title or file_path.stem

        # Convert paragraphs to Markdown
        sections: list[str] = []
        lines: list[str] = []
        for para in doc.paragraphs:
            text = para.text.strip()
            if not text:
                lines.append("")
                continue

            style_name = para.style.name if para.style else ""
            if style_name.startswith("Heading"):
                # Extract heading level
                level = 1
                for c in style_name:
                    if c.isdigit():
                        level = int(c)
                        break
                prefix = "#" * min(level, 6)
                lines.append(f"\n{prefix} {text}\n")
                sections.append(text)
            elif style_name.startswith("List") or text.startswith(("- ", "* ", "• ")):
                lines.append(f"- {text.lstrip('- *•')}")
            else:
                lines.append(text)

        content = "\n".join(lines)
        doc_id = f"DOC-{file_path.stem}"

        return ParsedDocument(
            doc_id=doc_id,
            doc_type="docx",
            title=title,
            content=content,
            metadata=metadata,
            sections=sections,
        )
