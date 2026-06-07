"""XMind mind-map parser — converts topic tree to nested Markdown."""
from __future__ import annotations
from pathlib import Path
from typing import Any

from src.parsers.base_parser import BaseParser, ParsedDocument


class XmindParser(BaseParser):
    """Parse .xmind files into nested Markdown.

    XMind topic tree → nested Markdown headings + bullet lists.
    This is distinct from the case import script (scripts/import_xmind_cases.py)
    which maps topics to TestCase structure.
    """

    def supported_extensions(self) -> list[str]:
        return [".xmind"]

    def parse(self, file_path: Path) -> ParsedDocument:
        self._validate_file(file_path)
        try:
            import xmindparser
        except ImportError:
            raise ImportError(
                "xmindparser is required for XMind parsing. "
                "Install with: pip install xmindparser"
            )

        content_dict = xmindparser.xmind_to_dict(str(file_path))
        title = file_path.stem
        sections: list[str] = []

        md_lines: list[str] = [f"# {title}\n"]

        if content_dict:
            for sheet in content_dict:
                sheet_title = sheet.get('title', '')
                if sheet_title:
                    md_lines.append(f"## {sheet_title}\n")
                    sections.append(sheet_title)

                root_topic = sheet.get('topic', {})
                if root_topic:
                    root_title = root_topic.get('title', '')
                    if root_title:
                        sections.append(root_title)
                    self._render_topic(root_topic, md_lines, depth=3)

        content = "\n".join(md_lines)
        doc_id = f"DOC-{file_path.stem}"

        return ParsedDocument(
            doc_id=doc_id,
            doc_type="xmind",
            title=title,
            content=content,
            metadata={"source_file": str(file_path)},
            sections=sections,
        )

    def _render_topic(self, topic: dict[str, Any], lines: list[str], depth: int) -> None:
        """Recursively render a topic and its children to Markdown."""
        title = topic.get('title', '')
        if title:
            prefix = "#" * min(depth, 6)
            lines.append(f"\n{prefix} {title}\n")

        # Notes
        note = topic.get('note', '')
        if note:
            lines.append(f"> {note}\n")

        # Children
        children = topic.get('topics', [])
        for child in children:
            child_title = child.get('title', '')
            if child_title:
                lines.append(f"- **{child_title}**")
                # Grandchildren
                grandchildren = child.get('topics', [])
                for gc in grandchildren:
                    gc_title = gc.get('title', '')
                    if gc_title:
                        lines.append(f"  - {gc_title}")
