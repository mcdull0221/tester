"""Unit tests for document parsers."""
import pytest
import tempfile
from pathlib import Path

from src.parsers.markdown_parser import MarkdownParser
from src.parsers.docx_parser import DocxParser
from src.parsers.pdf_parser import PdfParser
from src.parsers.html_parser import HtmlParser
from src.parsers.excel_parser import ExcelParser
from src.parsers.xmind_parser import XmindParser
from src.parsers.parser_registry import ParserRegistry
from src.parsers.base_parser import ParsedDocument


class TestMarkdownParser:
    """Markdown document parsing."""

    def test_parse_basic_markdown(self, tmp_path):
        md_file = tmp_path / "test.md"
        md_file.write_text("""# Test Document

## Section A
Content for section A.

## Section B
Content for section B.
""", encoding='utf-8')
        parser = MarkdownParser()
        doc = parser.parse(md_file)

        assert doc.doc_type == "markdown"
        assert doc.title == "test"
        assert "Section A" in doc.content
        assert len(doc.sections) == 3  # H1 + H2 + H2

    def test_parse_with_frontmatter(self, tmp_path):
        md_file = tmp_path / "fm.md"
        md_file.write_text("""---
title: My Custom Title
author: tester
---

# Heading
Body content.
""", encoding='utf-8')
        parser = MarkdownParser()
        doc = parser.parse(md_file)

        assert doc.title == "My Custom Title"
        assert doc.metadata.get("author") == "tester"
        assert "# Heading" in doc.content

    def test_supported_extensions(self):
        parser = MarkdownParser()
        assert ".md" in parser.supported_extensions()
        assert ".markdown" in parser.supported_extensions()

    def test_parse_nonexistent_file(self, tmp_path):
        parser = MarkdownParser()
        with pytest.raises(FileNotFoundError):
            parser.parse(tmp_path / "nonexistent.md")


class TestHtmlParser:
    """HTML document parsing."""

    def test_parse_basic_html(self, tmp_path):
        html_file = tmp_path / "test.html"
        html_file.write_text("""<!DOCTYPE html>
<html><head><title>Test Page</title></head>
<body>
<h1>Main Heading</h1>
<p>This is a paragraph.</p>
<ul><li>Item 1</li><li>Item 2</li></ul>
</body></html>
""", encoding='utf-8')
        parser = HtmlParser()
        doc = parser.parse(html_file)

        assert doc.doc_type == "html"
        assert doc.title == "Test Page"
        assert "Main Heading" in doc.content
        assert "Item 1" in doc.content

    def test_supported_extensions(self):
        parser = HtmlParser()
        assert ".html" in parser.supported_extensions()
        assert ".htm" in parser.supported_extensions()


class TestParserRegistry:
    """Parser registry mapping."""

    def test_find_parser_for_extension(self):
        registry = ParserRegistry()
        assert registry.get_parser(Path("doc.md")) is not None
        assert registry.get_parser(Path("doc.docx")) is not None
        assert registry.get_parser(Path("doc.pdf")) is not None
        assert registry.get_parser(Path("doc.html")) is not None
        assert registry.get_parser(Path("doc.xlsx")) is not None
        assert registry.get_parser(Path("doc.xmind")) is not None

    def test_unsupported_extension(self):
        registry = ParserRegistry()
        assert registry.get_parser(Path("doc.xyz")) is None

    def test_parse_file_with_registry(self, tmp_path):
        md_file = tmp_path / "test.md"
        md_file.write_text("# Hello\nWorld", encoding='utf-8')
        registry = ParserRegistry()
        doc = registry.parse_file(md_file)
        assert doc.doc_type == "markdown"
        assert "Hello" in doc.content

    def test_parse_unsupported_raises(self, tmp_path):
        bad_file = tmp_path / "test.xyz"
        bad_file.write_text("data")
        registry = ParserRegistry()
        with pytest.raises(ValueError, match="No parser registered"):
            registry.parse_file(bad_file)


class TestParsedDocument:
    """ParsedDocument dataclass behavior."""

    def test_char_count(self):
        doc = ParsedDocument(
            doc_id="DOC-TEST", doc_type="markdown",
            title="Test", content="Hello World",
        )
        assert doc.char_count == 11

    def test_to_summary(self):
        doc = ParsedDocument(
            doc_id="DOC-001", doc_type="pdf",
            title="Long Document Title That Exceeds 60 Chars For Truncation Test",
            content="Some content here.",
            sections=["S1", "S2"],
        )
        summary = doc.to_summary()
        assert "DOC-001" in summary
        assert "pdf" in summary
