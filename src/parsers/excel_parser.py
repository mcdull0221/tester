"""Excel workbook parser — converts sheets to Markdown tables for knowledge base."""
from __future__ import annotations
from pathlib import Path

from src.parsers.base_parser import BaseParser, ParsedDocument


class ExcelParser(BaseParser):
    """Parse .xlsx/.xls files into Markdown tables for knowledge base ingestion.

    This is distinct from the case import script (scripts/import_excel_cases.py)
    which imports test cases into CaseStore. This parser treats Excel as a general
    document format for the RAG knowledge base.
    """

    def supported_extensions(self) -> list[str]:
        return [".xlsx", ".xls"]

    def parse(self, file_path: Path) -> ParsedDocument:
        self._validate_file(file_path)
        try:
            import openpyxl
        except ImportError:
            raise ImportError(
                "openpyxl is required for Excel parsing. "
                "Install with: pip install openpyxl"
            )

        wb = openpyxl.load_workbook(str(file_path), read_only=True, data_only=True)
        title = file_path.stem
        sheet_names = wb.sheetnames
        sections: list[str] = list(sheet_names)

        md_parts: list[str] = [f"# {title}\n"]
        for sheet_name in sheet_names:
            ws = wb[sheet_name]
            md_parts.append(f"\n## {sheet_name}\n")

            rows = list(ws.iter_rows(values_only=True))
            if not rows:
                md_parts.append("*(空表)*\n")
                continue

            # Limit rows to avoid huge tables (max 200 rows)
            max_rows = min(len(rows), 200)
            rows = rows[:max_rows]

            # Build Markdown table
            for row_idx, row in enumerate(rows):
                cells = [str(c) if c is not None else "" for c in row]
                # Truncate long cell values
                cells = [c[:200] + "..." if len(c) > 200 else c for c in cells]
                md_parts.append("| " + " | ".join(cells) + " |")
                if row_idx == 0:
                    md_parts.append("|" + "|".join(["---"] * len(cells)) + "|")
            md_parts.append("")

        content = "\n".join(md_parts)
        wb.close()

        doc_id = f"DOC-{file_path.stem}"

        return ParsedDocument(
            doc_id=doc_id,
            doc_type="excel",
            title=title,
            content=content,
            metadata={
                "source_file": str(file_path),
                "sheet_names": sheet_names,
                "sheet_count": len(sheet_names),
            },
            sections=sections,
        )
