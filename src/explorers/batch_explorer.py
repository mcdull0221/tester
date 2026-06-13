"""Batch Explorer — explore multiple modules at once."""
from __future__ import annotations
import time
from loguru import logger


class BatchExplorer:
    """Explore multiple modules in batch."""

    def __init__(self):
        self.results = []

    def build_url_list(self, base_url: str, modules: list[str]) -> list[str]:
        """Build URL list from base URL and module names."""
        urls = []
        for module in modules:
            url = f"{base_url}/#/device/list/iot"  # Default to device list
            urls.append(url)
        return urls

    def explore_batch(self, base_url: str, modules: list[str],
                      max_depth: int = 1) -> dict:
        """Explore multiple modules in batch."""
        from src.explorers.explorer_agent import ExplorerAgent
        results = []
        for module in modules:
            logger.info(f"[BatchExplorer] Exploring module: {module}")
            try:
                agent = ExplorerAgent(headless=True)
                result = agent.explore_url(base_url, module, max_depth)
                results.append({
                    "module": module,
                    "pages": result.get("pages_visited", 0),
                    "interactions": len(result.get("interactions", [])),
                    "scenarios": len(result.get("scenarios", [])),
                    "status": "success",
                })
            except Exception as e:
                logger.error(f"[BatchExplorer] Failed to explore {module}: {e}")
                results.append({
                    "module": module,
                    "pages": 0,
                    "interactions": 0,
                    "scenarios": 0,
                    "status": "failed",
                    "error": str(e),
                })
            time.sleep(2)
        return self.merge_results(results)

    def merge_results(self, results: list[dict]) -> dict:
        """Merge batch exploration results."""
        total_pages = sum(r.get("pages", 0) for r in results)
        total_scenarios = sum(r.get("scenarios", 0) for r in results)
        total_interactions = sum(r.get("interactions", 0) for r in results)
        successful = sum(1 for r in results if r.get("status") == "success")
        return {
            "modules": len(results),
            "successful": successful,
            "total_pages": total_pages,
            "total_scenarios": total_scenarios,
            "total_interactions": total_interactions,
            "details": results,
        }
