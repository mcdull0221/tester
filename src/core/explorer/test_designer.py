"""Test designer — generate test cases from analysis (skeleton for Phase 1a)."""
from __future__ import annotations


class TestDesigner:
    """Design test cases from page analysis (placeholder)."""

    def generate_seed_cases(self, requirements: dict) -> list[dict]:
        """Generate seed cases from requirements."""
        cases = []
        for point in requirements.get("functional_points", []):
            cases.append({
                "name": point,
                "priority": "P1",
                "source": "requirement",
                "status": "pending",
                "steps": [],
            })
        return cases

    def design_from_analysis(self, analysis: dict) -> list[dict]:
        """Generate test cases from analysis result.

        Args:
            analysis: StructuredAnalysis dict
        Returns:
            List of test case dicts
        """
        # TODO: Integrate with LLM in Phase 4
        cases = []
        for tag in analysis.get("component_tags", []):
            cases.append({
                "name": f"Test {tag}",
                "priority": "P2",
                "steps": [{"action": "tap", "target": tag}],
            })
        return cases
