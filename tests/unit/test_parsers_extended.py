"""Extended parser tests — covering docx, pdf, excel, xmind parsers."""
import pytest
import json
import zipfile
from pathlib import Path

from src.parsers.docx_parser import DocxParser
from src.parsers.pdf_parser import PdfParser
from src.parsers.excel_parser import ExcelParser
from src.parsers.xmind_parser import XmindParser


# ── Helpers ────────────────────────────────────────────────

def _create_minimal_docx(path: Path) -> None:
    """Create a minimal .docx file with python-docx."""
    from docx import Document
    doc = Document()
    doc.core_properties.title = "Test DOCX Title"
    doc.core_properties.author = "Test Author"
    doc.add_heading("Section One", level=1)
    doc.add_paragraph("This is a paragraph with some text.")
    doc.add_heading("Section Two", level=2)
    doc.add_paragraph("Another paragraph.")
    doc.save(str(path))


def _create_minimal_pdf(path: Path) -> None:
    """Create a minimal PDF file with pypdf."""
    from pypdf import PdfWriter
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    # Add some text via annotation-like approach isn't great with pypdf.
    # Instead, just create a blank page — pypdf will extract empty or minimal text.
    with open(path, 'wb') as f:
        writer.write(f)


def _create_minimal_xlsx(path: Path) -> None:
    """Create a minimal .xlsx file with openpyxl."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    ws.append(["Header A", "Header B", "Header C"])
    ws.append(["Value 1", "Value 2", "Value 3"])
    ws.append(["Value 4", "Value 5", "Value 6"])
    wb.save(str(path))


def _create_minimal_xmind(path: Path) -> None:
    """Create a minimal .xmind file (ZIP with content.json)."""
    content = [{
        "id": "sheet1",
        "title": "Test Sheet",
        "rootTopic": {
            "id": "root1",
            "title": "Root Topic",
            "notes": {"plain": {"content": "Some note text"}},
            "children": {
                "attached": [
                    {
                        "id": "child1",
                        "title": "Child Topic A",
                        "children": {
                            "attached": [
                                {"id": "gc1", "title": "Grandchild 1"},
                                {"id": "gc2", "title": "Grandchild 2"},
                            ]
                        }
                    },
                    {
                        "id": "child2",
                        "title": "Child Topic B",
                    }
                ]
            }
        }
    }]
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('content.json', json.dumps(content, ensure_ascii=False))


# ── DocxParser Tests ───────────────────────────────────────

class TestDocxParser:
    """DOCX document parsing."""

    def test_parse_basic_docx(self, tmp_path):
        docx_file = tmp_path / "test.docx"
        _create_minimal_docx(docx_file)
        parser = DocxParser()
        doc = parser.parse(docx_file)

        assert doc.doc_type == "docx"
        assert doc.title == "Test DOCX Title"
        assert "Section One" in doc.content
        assert "Section Two" in doc.content
        assert "This is a paragraph" in doc.content
        assert doc.metadata.get("author") == "Test Author"

    def test_parse_docx_sections(self, tmp_path):
        docx_file = tmp_path / "sections.docx"
        _create_minimal_docx(docx_file)
        parser = DocxParser()
        doc = parser.parse(docx_file)

        assert "Section One" in doc.sections
        assert "Section Two" in doc.sections
        assert doc.doc_id == "DOC-sections"

    def test_supported_extensions(self):
        parser = DocxParser()
        assert ".docx" in parser.supported_extensions()

    def test_parse_nonexistent_file(self, tmp_path):
        parser = DocxParser()
        with pytest.raises(FileNotFoundError):
            parser.parse(tmp_path / "nonexistent.docx")


# ── PdfParser Tests ────────────────────────────────────────

class TestPdfParser:
    """PDF document parsing."""

    def test_parse_basic_pdf(self, tmp_path):
        pdf_file = tmp_path / "test.pdf"
        _create_minimal_pdf(pdf_file)
        parser = PdfParser()
        doc = parser.parse(pdf_file)

        assert doc.doc_type == "pdf"
        assert doc.title == "test"  # fallback to stem since no metadata title
        assert doc.metadata.get("page_count") == 1
        assert doc.doc_id == "DOC-test"

    def test_parse_pdf_metadata(self, tmp_path):
        """PDF with explicit metadata."""
        from pypdf import PdfWriter
        pdf_file = tmp_path / "meta.pdf"
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.add_metadata({
            '/Title': 'Explicit PDF Title',
            '/Author': 'PDF Author',
        })
        with open(pdf_file, 'wb') as f:
            writer.write(f)

        parser = PdfParser()
        doc = parser.parse(pdf_file)

        assert doc.title == "Explicit PDF Title"
        assert doc.metadata.get("author") == "PDF Author"
        assert doc.metadata.get("page_count") == 1

    def test_supported_extensions(self):
        parser = PdfParser()
        assert ".pdf" in parser.supported_extensions()

    def test_parse_nonexistent_file(self, tmp_path):
        parser = PdfParser()
        with pytest.raises(FileNotFoundError):
            parser.parse(tmp_path / "nonexistent.pdf")


# ── ExcelParser Tests ──────────────────────────────────────

class TestExcelParser:
    """Excel workbook parsing for knowledge base."""

    def test_parse_basic_xlsx(self, tmp_path):
        xlsx_file = tmp_path / "test.xlsx"
        _create_minimal_xlsx(xlsx_file)
        parser = ExcelParser()
        doc = parser.parse(xlsx_file)

        assert doc.doc_type == "excel"
        assert doc.title == "test"
        assert "Sheet1" in doc.content
        assert "Header A" in doc.content
        assert "Value 1" in doc.content
        assert "Value 4" in doc.content
        assert doc.metadata.get("sheet_count") == 1
        assert "Sheet1" in doc.metadata.get("sheet_names", [])

    def test_parse_xlsx_sections(self, tmp_path):
        xlsx_file = tmp_path / "sections.xlsx"
        _create_minimal_xlsx(xlsx_file)
        parser = ExcelParser()
        doc = parser.parse(xlsx_file)

        assert "Sheet1" in doc.sections

    def test_supported_extensions(self):
        parser = ExcelParser()
        assert ".xlsx" in parser.supported_extensions()
        assert ".xls" in parser.supported_extensions()

    def test_parse_nonexistent_file(self, tmp_path):
        parser = ExcelParser()
        with pytest.raises(FileNotFoundError):
            parser.parse(tmp_path / "nonexistent.xlsx")

    def test_parse_empty_sheet(self, tmp_path):
        """Sheet with no data rows."""
        from openpyxl import Workbook
        xlsx_file = tmp_path / "empty.xlsx"
        wb = Workbook()
        wb.active.title = "EmptySheet"
        wb.save(str(xlsx_file))

        parser = ExcelParser()
        doc = parser.parse(xlsx_file)

        assert "(空表)" in doc.content
        assert "EmptySheet" in doc.content


# ── XmindParser Tests ──────────────────────────────────────

class TestXmindParser:
    """XMind mind-map parsing."""

    def test_parse_basic_xmind(self, tmp_path):
        xmind_file = tmp_path / "test.xmind"
        _create_minimal_xmind(xmind_file)
        parser = XmindParser()
        doc = parser.parse(xmind_file)

        assert doc.doc_type == "xmind"
        assert doc.title == "test"
        assert "Root Topic" in doc.content
        assert "Child Topic A" in doc.content
        assert "Child Topic B" in doc.content
        assert "Grandchild 1" in doc.content
        assert "Grandchild 2" in doc.content

    def test_parse_xmind_sections(self, tmp_path):
        xmind_file = tmp_path / "sections.xmind"
        _create_minimal_xmind(xmind_file)
        parser = XmindParser()
        doc = parser.parse(xmind_file)

        assert "Test Sheet" in doc.sections
        assert "Root Topic" in doc.sections

    def test_parse_xmind_note(self, tmp_path):
        xmind_file = tmp_path / "note.xmind"
        _create_minimal_xmind(xmind_file)
        parser = XmindParser()
        doc = parser.parse(xmind_file)

        assert "Some note text" in doc.content

    def test_supported_extensions(self):
        parser = XmindParser()
        assert ".xmind" in parser.supported_extensions()

    def test_parse_nonexistent_file(self, tmp_path):
        parser = XmindParser()
        with pytest.raises(FileNotFoundError):
            parser.parse(tmp_path / "nonexistent.xmind")

    def test_parse_empty_xmind(self, tmp_path):
        """XMind with minimal content — single topic, no children."""
        content = [{
            "id": "s1",
            "title": "Minimal Sheet",
            "rootTopic": {"id": "r1", "title": "Only Topic"}
        }]
        xmind_file = tmp_path / "minimal.xmind"
        with zipfile.ZipFile(xmind_file, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('content.json', json.dumps(content))

        parser = XmindParser()
        doc = parser.parse(xmind_file)

        assert doc.doc_type == "xmind"
        assert "Only Topic" in doc.content
        assert "Minimal Sheet" in doc.content
