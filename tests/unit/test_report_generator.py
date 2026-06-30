"""Tests for ReportGenerator — 探索报告生成。"""
import os, sys
sys.path.insert(0, '.')
import pytest
from src.storage.experience_store import ExperienceStore
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from src.core.explorer.report_generator import ReportGenerator


@pytest.fixture
def setup():
    exp_db = "data/test_report_exp.db"
    kg_db = "data/test_report_kg.db"
    for f in [exp_db, kg_db]:
        if os.path.exists(f):
            os.remove(f)
    exp_store = ExperienceStore(exp_db)
    kg_store = KnowledgeGraphStore(kg_db)
    gen = ReportGenerator(exp_store, kg_store)
    yield gen, exp_store, kg_store
    exp_store.close()
    kg_store.close()
    for f in [exp_db, kg_db]:
        if os.path.exists(f):
            os.remove(f)


def test_generate_report(setup):
    gen, _, kg_store = setup
    # Create mock data
    kg_store._conn.execute(
        "INSERT INTO exploration_paths (path_id, root_url, target, strategy, status, step_count, pages_discovered, cases_generated, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("path_rpt_001", "http://test.com", "http://test.com", "deep", "completed", 5, 3, 4, "2026-06-30T10:00:00"),
    )
    for i in range(1, 6):
        kg_store._conn.execute(
            "INSERT INTO exploration_steps (path_id, step_number, from_url, to_url, action, element_text, success) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("path_rpt_001", i, "http://test.com", "http://test.com/page", "aiAct", f"action_{i}", 1 if i <= 4 else 0),
        )
    kg_store._conn.commit()

    report = gen.generate("path_rpt_001")
    assert report is not None
    assert "path_rpt_001" in report
    assert "5" in report  # step count
    assert "3" in report  # pages discovered


def test_generate_report_saves_file(setup):
    gen, _, kg_store = setup
    kg_store._conn.execute(
        "INSERT INTO exploration_paths (path_id, root_url, target, strategy, status, step_count, pages_discovered, cases_generated, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("path_rpt_002", "http://test.com", "http://test.com", "broad", "completed", 3, 2, 2, "2026-06-30T10:00:00"),
    )
    kg_store._conn.commit()

    report_path = gen.generate_and_save("path_rpt_002")
    assert report_path is not None
    assert os.path.exists(report_path)
    os.remove(report_path)


def test_generate_report_not_found(setup):
    gen, _, _ = setup
    report = gen.generate("nonexistent_path")
    assert report is None
