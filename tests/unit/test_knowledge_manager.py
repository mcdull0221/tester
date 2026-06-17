"""Tests for KnowledgeManager."""
import pytest
import tempfile
import os
from src.agents.knowledge_manager import KnowledgeManager
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from src.storage.experiment_store import ExperimentStore


@pytest.fixture
def manager():
    db1 = tempfile.mktemp(suffix=".db")
    db2 = tempfile.mktemp(suffix=".db")
    kg = KnowledgeGraphStore(db_path=db1)
    es = ExperimentStore(db_path=db2)
    mgr = KnowledgeManager(knowledge_graph=kg, experiment_store=es)
    yield mgr
    kg.close()
    es.close()
    os.unlink(db1)
    os.unlink(db2)


class TestKnowledgeManager:
    def test_record_page(self, manager):
        manager.record_page(url="https://example.com", title="test", page_type="list")
        pages = manager.knowledge_graph.list_all_pages()
        assert any(p["url"] == "https://example.com" for p in pages)

    def test_record_test_result(self, manager):
        run_id = manager.record_test_start(module="device", url="https://example.com")
        manager.record_test_step(run_id, case="c1", priority="P0", step=1,
                                 action="click", target="btn", expected="ok",
                                 executed=True, passed=True)
        manager.record_test_end(run_id, total=1, passed=1, failed=0)
        run = manager.experiment_store.get_run(run_id)
        assert run["passed"] == 1

    def test_record_discovery(self, manager):
        manager.record_discovery(url="https://example.com", title="new",
                                  page_type="form", element_count=5)
        patterns = manager.experiment_store.get_patterns_for_page("https://example.com")
        assert len(patterns) > 0

    def test_get_page_knowledge(self, manager):
        manager.record_page(url="https://example.com", title="test", page_type="list")
        manager.record_discovery(url="https://example.com", title="d1", page_type="list", element_count=5)
        knowledge = manager.get_page_knowledge("https://example.com")
        assert knowledge is not None
        assert knowledge["page"]["url"] == "https://example.com"
