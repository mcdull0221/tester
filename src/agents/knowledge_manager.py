"""KnowledgeManager — coordinates knowledge graph and experiment store."""
from __future__ import annotations
from loguru import logger


class KnowledgeManager:
    """Coordinate knowledge graph and experiment store."""

    def __init__(self, knowledge_graph, experiment_store):
        self.knowledge_graph = knowledge_graph
        self.experiment_store = experiment_store

    def record_page(self, url: str, title: str, page_type: str = "unknown",
                    element_count: int = 0):
        self.knowledge_graph.add_page_node(
            url=url, title=title, page_type=page_type,
            element_count=element_count, depth_score=min(element_count / 20, 1.0))

    def record_test_start(self, module: str, url: str) -> int:
        return self.experiment_store.create_run(module=module, url=url)

    def record_test_step(self, run_id: int, case: str, priority: str,
                         step: int, action: str, target: str, expected: str,
                         executed: bool, passed: bool, error: str = ""):
        self.experiment_store.add_step(
            run_id=run_id, case_name=case, priority=priority,
            step_num=step, action=action, target=target, expected=expected,
            executed=executed, passed=passed, error=error)

    def record_test_end(self, run_id: int, total: int, passed: int, failed: int):
        self.experiment_store.update_run(
            run_id, total_cases=total, passed=passed, failed=failed, status="completed")

    def record_discovery(self, url: str, title: str, page_type: str, element_count: int):
        self.record_page(url, title, page_type, element_count)
        self.experiment_store.add_pattern(
            pattern_type="page_discovered", description=f"{title} ({page_type})",
            page_url=url, frequency=1)

    def get_page_knowledge(self, url: str):
        page = self.knowledge_graph.get_page_node(url)
        if not page:
            return None
        cases = self.knowledge_graph.get_test_cases_for_page(url)
        bugs = self.knowledge_graph.get_bugs_for_page(url)
        patterns = self.experiment_store.get_patterns_for_page(url)
        snapshot = self.experiment_store.get_snapshot(url)
        return {
            "page": page,
            "cases": cases,
            "bugs": bugs,
            "patterns": patterns,
            "snapshot": snapshot,
        }
