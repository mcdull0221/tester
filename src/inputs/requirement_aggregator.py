"""Requirement aggregator — collects requirements from multiple sources."""
from __future__ import annotations
import re


class RequirementAggregator:
    """Aggregate requirements from multiple input sources."""

    def collect(self, inputs: list[dict]) -> dict:
        """Collect and merge requirements from multiple sources.

        Args:
            inputs: List of {"type": str, ...} dicts
                - type="document": {"content": str}
                - type="figma": {"url": str}
                - type="calicat": {"url": str}
        Returns:
            Merged requirements dict with ui_elements, functional_points, etc.
        """
        result = {
            "ui_elements": [],
            "navigation": [],
            "functional_points": [],
            "acceptance_criteria": [],
            "design_screenshots": [],
        }

        for inp in inputs:
            source_type = inp.get("type", "")

            if source_type == "document":
                doc_result = self._parse_document(inp.get("content", ""))
                result["functional_points"].extend(doc_result["functional_points"])
                result["acceptance_criteria"].extend(doc_result["acceptance_criteria"])

            elif source_type == "figma":
                # Figma integration would go here
                pass

            elif source_type == "calicat":
                # Calicat integration would go here
                pass

        # Deduplicate
        result["functional_points"] = list(dict.fromkeys(result["functional_points"]))
        result["acceptance_criteria"] = list(dict.fromkeys(result["acceptance_criteria"]))

        return result

    def _parse_document(self, content: str) -> dict:
        """Parse document content to extract functional points."""
        functional_points = []
        acceptance_criteria = []

        # Extract functional points from various formats:
        # 1. Standard numbered items: "1. xxx", "1、xxx", "1）xxx"
        # 2. Chinese prefix: "功能点1：xxx"
        # 3. Bullet points: "- xxx", "* xxx"
        # 4. Plain text lines (fallback)
        fp_pattern = re.compile(
            r'(?:^|\n)\s*(?:'
            r'\d+[.、）):\s]+\s*'  # numbered items
            r'|[-*]\s*'  # bullet points
            r'|\u529f\u80fd\u70b9\s*\d+\s*[：:]\s*'  # 功能点N：
            r')?(.+)'
        )
        for match in fp_pattern.finditer(content):
            text = match.group(1).strip()
            if len(text) >= 2:
                functional_points.append(text)

        # Extract acceptance criteria (lines with "应" or "必须" or "可以")
        for line in content.split('\n'):
            line = line.strip()
            if any(kw in line for kw in ["应", "必须", "可以", "验证", "检查"]):
                if len(line) >= 5:
                    acceptance_criteria.append(line)

        return {
            "functional_points": functional_points,
            "acceptance_criteria": acceptance_criteria,
        }
