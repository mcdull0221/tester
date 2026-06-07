"""HTML document parser."""
from __future__ import annotations
from pathlib import Path
import re

from src.parsers.base_parser import BaseParser, ParsedDocument


class HtmlParser(BaseParser):
    """Parse .html files using BeautifulSoup, converting to Markdown text."""

    def supported_extensions(self) -> list[str]:
        return [".html", ".htm"]

    def parse(self, file_path: Path) -> ParsedDocument:
        self._validate_file(file_path)
        try:
            from bs4 import BeautifulSoup
        except ImportError:
            raise ImportError(
                "beautifulsoup4 is required for HTML parsing. "
                "Install with: pip install beautifulsoup4"
            )

        html_content = file_path.read_text(encoding='utf-8', errors='replace')
        soup = BeautifulSoup(html_content, 'lxml')

        # Extract title
        title_tag = soup.find('title')
        title = title_tag.get_text(strip=True) if title_tag else file_path.stem

        # Remove script and style elements
        for tag in soup(['script', 'style', 'nav', 'footer']):
            tag.decompose()

        # Extract section headings
        sections: list[str] = []
        for h in soup.find_all(['h1', 'h2', 'h3', 'h4', 'h5', 'h6']):
            text = h.get_text(strip=True)
            if text:
                sections.append(text)

        # Convert to Markdown
        md_parts: list[str] = [f"# {title}\n"]

        # Process body content
        body = soup.find('body') or soup
        for element in body.descendants:
            if element.name in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
                level = int(element.name[1])
                md_parts.append(f"\n{'#' * level} {element.get_text(strip=True)}\n")
            elif element.name == 'p':
                text = element.get_text(strip=True)
                if text:
                    md_parts.append(text + "\n")
            elif element.name == 'li':
                text = element.get_text(strip=True)
                if text:
                    md_parts.append(f"- {text}\n")
            elif element.name == 'a' and element.get('href'):
                text = element.get_text(strip=True)
                href = element['href']
                if text and not text.startswith('#'):
                    md_parts.append(f"[{text}]({href})\n")

        content = "\n".join(md_parts)
        # Clean up: remove excessive blank lines
        content = re.sub(r'\n{3,}', '\n\n', content)

        doc_id = f"DOC-{file_path.stem}"

        return ParsedDocument(
            doc_id=doc_id,
            doc_type="html",
            title=title,
            content=content.strip(),
            metadata={"source_file": str(file_path)},
            sections=sections,
        )
