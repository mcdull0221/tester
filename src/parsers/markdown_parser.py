"""Markdown document parser."""
from __future__ import annotations
from pathlib import Path
import re

from src.parsers.base_parser import BaseParser, ParsedDocument


class MarkdownParser(BaseParser):
    """Parse .md files, extracting frontmatter, headings, and content."""

    def supported_extensions(self) -> list[str]:
        return [".md", ".markdown"]

    def parse(self, file_path: Path) -> ParsedDocument:
        self._validate_file(file_path)
        content = file_path.read_text(encoding='utf-8', errors='replace')

        # Extract YAML frontmatter if present
        title = file_path.stem
        metadata: dict = {"source_file": str(file_path)}
        body = content

        fm_match = re.match(r'^---\s*\n(.*?)\n---\s*\n', content, re.DOTALL)
        if fm_match:
            frontmatter = fm_match.group(1)
            body = content[fm_match.end():]
            for line in frontmatter.split('\n'):
                if ':' in line:
                    key, _, val = line.partition(':')
                    metadata[key.strip()] = val.strip().strip('"\'')
            if 'title' in metadata:
                title = metadata['title']

        # Extract section headings
        sections = re.findall(r'^#{1,6}\s+(.+)$', body, re.MULTILINE)

        doc_id = f"DOC-{file_path.stem}"

        return ParsedDocument(
            doc_id=doc_id,
            doc_type="markdown",
            title=title,
            content=body.strip(),
            metadata=metadata,
            sections=sections,
        )
