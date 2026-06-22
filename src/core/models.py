"""Core data structures for exploratory testing."""
from __future__ import annotations
import hashlib
from dataclasses import dataclass, field


@dataclass
class Element:
    """Unified element description — cross-platform."""
    id: str
    role: str  # button / input / text / image / list / ...
    text: str
    bbox: tuple[int, int, int, int]  # (x1, y1, x2, y2)
    raw: dict  # platform-specific original data
    platform: str  # web / android / miniprogram
    confidence: float  # VL localization confidence 0-1


@dataclass
class StructuredAnalysis:
    """VL analysis result — structured tags + free text."""
    page_type: str  # list_page / form_page / detail_page / ...
    component_tags: list[str]  # ["search_bar", "data_table", "pagination"]
    action_tags: list[str]  # ["tap_button", "input_text", "scroll_list"]
    gap_category: str | None  # no_response / missing_element / wrong_behavior / None
    page_summary: str
    elements_description: str
    gap_description: str | None

    def fingerprint(self, page_url: str) -> str:
        """Generate structured fingerprint for deduplication."""
        raw = f"{page_url}:{self.component_tags}:{self.gap_category}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]
