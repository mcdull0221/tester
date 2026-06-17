"""Parse requirement documents from various sources."""
from __future__ import annotations
import re
from pathlib import Path
from loguru import logger


def parse_requirement(file_path: str = None, text_content: str = None) -> dict:
    """Parse a requirement document.

    Args:
        file_path: Path to a txt/md/html file
        text_content: Raw text content

    Returns:
        dict with keys: source, format, content, functional_points
    """
    if file_path:
        return _parse_file(file_path)
    elif text_content:
        return _parse_text(text_content)
    return {"source": "empty", "content": "", "functional_points": []}


def _parse_file(path: str) -> dict:
    p = Path(path)
    suffix = p.suffix.lower().lstrip(".")
    content = p.read_text(encoding="utf-8", errors="replace")

    if suffix == "html":
        content = re.sub(r'<[^>]+>', ' ', content)
        content = re.sub(r'\s+', ' ', content).strip()

    return {
        "source": "file",
        "format": suffix,
        "content": content[:10000],
        "functional_points": _extract_points(content),
    }


def _parse_text(text: str) -> dict:
    return {
        "source": "text",
        "format": "txt",
        "content": text[:10000],
        "functional_points": _extract_points(text),
    }


def _extract_points(content: str) -> list[str]:
    """Extract functional points from content."""
    points = []
    # Ensure content ends with newline for regex matching
    content_with_nl = content if content.endswith('\n') else content + '\n'
    for m in re.finditer(r'(?:^|\n)\s*(?:\d+[.、）)]\s*|[-*]\s*)(.+)', content_with_nl):
        text = m.group(1).strip()
        if len(text) >= 3:
            points.append(text)
    return points[:20]
