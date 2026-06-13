"""Exploration Monitor — track changes over time."""
from __future__ import annotations
from typing import Optional
from datetime import datetime, timedelta
from loguru import logger


class ExplorationMonitor:
    """Monitor exploration results for changes."""

    def __init__(self):
        self.baselines: dict[str, dict] = {}
        self.history: list[dict] = []
        self.scheduled_patrols: dict[str, dict] = {}

    def record_baseline(self, url: str, data: dict):
        """Record baseline exploration data."""
        self.baselines[url] = {
            "data": data,
            "recorded_at": datetime.now().isoformat(),
        }
        logger.info(f"[Monitor] Baseline recorded for {url}")

    def detect_changes(self, url: str, current_data: dict) -> list[dict]:
        """Detect changes from baseline."""
        changes = []
        baseline = self.baselines.get(url)
        if not baseline:
            changes.append({
                "type": "new_page",
                "description": "New page discovered",
                "severity": "info",
            })
            return changes
        baseline_data = baseline["data"]
        old_pages = baseline_data.get("pages", 0)
        new_pages = current_data.get("pages", 0)
        if new_pages != old_pages:
            changes.append({
                "type": "page_count_change",
                "description": f"Page count changed: {old_pages} -> {new_pages}",
                "severity": "warning" if abs(new_pages - old_pages) > 2 else "info",
            })
        old_elements = baseline_data.get("elements", 0)
        new_elements = current_data.get("elements", 0)
        if new_elements != old_elements:
            changes.append({
                "type": "element_count_change",
                "description": f"Element count changed: {old_elements} -> {new_elements}",
                "severity": "info",
            })
        return changes

    def get_history(self, url: str) -> list[dict]:
        """Get exploration history for a URL."""
        return [h for h in self.history if h.get("url") == url]

    def schedule_patrol(self, url: str, interval_hours: int = 24):
        """Schedule periodic patrol for a URL."""
        self.scheduled_patrols[url] = {
            "interval_hours": interval_hours,
            "last_run": None,
        }
        logger.info(f"[Monitor] Scheduled patrol for {url} every {interval_hours}h")

    def should_run_patrol(self, url: str) -> bool:
        """Check if patrol should run."""
        patrol = self.scheduled_patrols.get(url)
        if not patrol:
            return False
        if patrol["last_run"] is None:
            return True
        last_run = datetime.fromisoformat(patrol["last_run"])
        if datetime.now() - last_run >= timedelta(hours=patrol["interval_hours"]):
            return True
        return False

    def record_patrol_run(self, url: str):
        """Record that a patrol was run."""
        if url in self.scheduled_patrols:
            self.scheduled_patrols[url]["last_run"] = datetime.now().isoformat()
