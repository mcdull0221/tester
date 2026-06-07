"""Parser registry — maps file extensions to parser instances."""
from __future__ import annotations
from pathlib import Path
from typing import Optional

from src.parsers.base_parser import BaseParser, ParsedDocument
from src.parsers.markdown_parser import MarkdownParser
from src.parsers.docx_parser import DocxParser
from src.parsers.pdf_parser import PdfParser
from src.parsers.html_parser import HtmlParser
from src.parsers.excel_parser import ExcelParser
from src.parsers.xmind_parser import XmindParser


class ParserRegistry:
    """Registry that maps file extensions to the appropriate parser.

    Usage:
        registry = ParserRegistry()
        doc = registry.parse_file(Path("docs/requirements.md"))
    """

    def __init__(self):
        self._parsers: dict[str, BaseParser] = {}
        self._register_defaults()

    def _register_defaults(self) -> None:
        """Register all built-in parsers."""
        defaults: list[BaseParser] = [
            MarkdownParser(),
            DocxParser(),
            PdfParser(),
            HtmlParser(),
            ExcelParser(),
            XmindParser(),
        ]
        for parser in defaults:
            for ext in parser.supported_extensions():
                self._parsers[ext] = parser

    def register(self, parser: BaseParser) -> None:
        """Register a custom parser."""
        for ext in parser.supported_extensions():
            self._parsers[ext] = parser

    def get_parser(self, file_path: Path) -> Optional[BaseParser]:
        """Get the parser for a given file, or None if unsupported."""
        ext = file_path.suffix.lower()
        return self._parsers.get(ext)

    def parse_file(self, file_path: Path) -> ParsedDocument:
        """Parse a file using the appropriate parser.

        Args:
            file_path: Path to the file to parse.

        Returns:
            ParsedDocument with content converted to Markdown.

        Raises:
            ValueError: If no parser is available for the file extension.
        """
        parser = self.get_parser(file_path)
        if parser is None:
            ext = file_path.suffix.lower()
            raise ValueError(
                f"No parser registered for extension '{ext}'. "
                f"Supported extensions: {list(self._parsers.keys())}"
            )
        return parser.parse(file_path)

    def supported_extensions(self) -> list[str]:
        """Return all supported file extensions."""
        return list(self._parsers.keys())
