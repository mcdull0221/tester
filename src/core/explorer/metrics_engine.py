"""MetricsEngine — 聪明度指标计算和追踪。"""
from __future__ import annotations
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.storage.experience_store import ExperienceStore
    from src.storage.knowledge_graph_store import KnowledgeGraphStore


class MetricsEngine:
    """Compute and track smartness metrics for the exploration platform."""

    def __init__(self, experience_store: ExperienceStore,
                 knowledge_store: KnowledgeGraphStore):
        self._exp = experience_store
        self._kg = knowledge_store

    def record_exploration_metrics(self, path_id: str):
        """Record metrics from a completed exploration path."""
        path_row = self._kg._conn.execute(
            "SELECT * FROM exploration_paths WHERE path_id = ?",
            (path_id,),
        ).fetchone()
        if not path_row:
            return
        path = dict(path_row)

        today = datetime.now().strftime("%Y-%m-%d")
        step_count = max(path.get("step_count", 1), 1)
        pages = max(path.get("pages_discovered", 0), 1)
        cases = path.get("cases_generated", 0)

        efficiency = round(pages / step_count, 3)
        self._exp.save_metric(today, "efficiency", efficiency, "web")

        case_yield = round(cases / step_count, 3)
        self._exp.save_metric(today, "case_yield", case_yield, "web")

        self._exp.save_metric(today, "page_diversity", pages, "web")

    def get_dashboard_metrics(self, days: int = 30) -> dict:
        """Return aggregated metrics for dashboard display."""
        eff_trend = self._exp.get_metric_trend("efficiency", days=days)
        reuse_trend = self._exp.get_metric_trend("reuse_rate", days=days)
        defect_trend = self._exp.get_metric_trend("defect_rate", days=days)

        latest_eff = eff_trend[-1]["metric_value"] if eff_trend else 0.0
        latest_reuse = reuse_trend[-1]["metric_value"] if reuse_trend else 0.0

        return {
            "efficiency_trend": eff_trend,
            "reuse_trend": reuse_trend,
            "defect_trend": defect_trend,
            "latest_efficiency": latest_eff,
            "latest_reuse_rate": latest_reuse,
        }
