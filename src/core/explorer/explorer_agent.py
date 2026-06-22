"""Explorer agent — orchestrates AI-driven exploratory testing."""
from __future__ import annotations
from dataclasses import dataclass, field
from src.adapters.base_adapter import BaseAdapter
from src.core.models import StructuredAnalysis


@dataclass
class StopConditions:
    """Exploration stop conditions."""
    coverage_stop: bool = True
    saturation_steps: int = 10
    max_steps: int = 100
    max_tokens: int = 500000
    max_wall_clock_sec: int = 1800


class ExplorerAgent:
    """AI-driven exploratory testing agent."""

    def __init__(self, db_path: str = "data/knowledge_graph.db"):
        self._db_path = db_path
        self._adapter: BaseAdapter | None = None
        self._stop = StopConditions()
        self._step_count = 0
        self._consecutive_no_new = 0
        self._action_history: list[dict] = []

    def connect(self, adapter: BaseAdapter, target: str, **kwargs) -> bool:
        """Connect adapter to target."""
        self._adapter = adapter
        return adapter.connect(target, **kwargs)

    def explore(self, target: str, requirements: dict = None,
                strategy: str = "broad") -> dict:
        """Run exploratory testing.

        Args:
            target: URL / package name / AppID
            requirements: Optional requirements from RequirementAggregator
            strategy: Exploration strategy (broad/deep/boundary/guided)
        Returns:
            Exploration results with pages, cases, gaps
        """
        if not self._adapter:
            raise RuntimeError("Not connected. Call connect() first.")

        results = {
            "pages_explored": [],
            "cases_generated": [],
            "gaps_found": [],
            "steps_taken": 0,
        }

        while not self._is_complete():
            # Step 1: Screenshot
            screenshot = self._adapter.screenshot()

            # Step 2: Analyze (structured tags)
            analysis = self._analyze(screenshot, requirements)

            # Step 3: Check for gaps
            if requirements and analysis.gap_category:
                results["gaps_found"].append({
                    "fingerprint": analysis.fingerprint(self._adapter.get_page_info()["url"]),
                    "category": analysis.gap_category,
                    "description": analysis.gap_description,
                })

            # Step 4: Decide next action
            action = self._decide(analysis, strategy)

            # Step 5: Execute
            if action:
                success = self._adapter.act(**action)
                self._action_history.append({**action, "success": success})
                self._step_count += 1

            results["steps_taken"] = self._step_count

        self._adapter.disconnect()
        return results

    def _is_complete(self) -> bool:
        """Check if exploration should stop."""
        if self._step_count >= self._stop.max_steps:
            return True
        if self._consecutive_no_new >= self._stop.saturation_steps:
            return True
        return False

    def _analyze(self, screenshot: bytes, requirements: dict = None) -> StructuredAnalysis:
        """Analyze screenshot with VL model (placeholder for now)."""
        # TODO: Integrate with actual VL model
        return StructuredAnalysis(
            page_type="unknown",
            component_tags=[],
            action_tags=[],
            gap_category=None,
            page_summary="",
            elements_description="",
            gap_description=None,
        )

    def _decide(self, analysis: StructuredAnalysis, strategy: str) -> dict | None:
        """Decide next action based on analysis (placeholder for now)."""
        # TODO: Integrate with LLM decision model
        return None
