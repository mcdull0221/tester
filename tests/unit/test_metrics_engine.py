"""Tests for MetricsEngine — 聪明度指标计算。"""
import os, sys
sys.path.insert(0, '.')
import pytest
from src.storage.experience_store import ExperienceStore
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from src.core.explorer.metrics_engine import MetricsEngine


@pytest.fixture
def setup():
    exp_db = "data/test_metrics_exp.db"
    kg_db = "data/test_metrics_kg.db"
    for f in [exp_db, kg_db]:
        if os.path.exists(f):
            os.remove(f)
    exp_store = ExperienceStore(exp_db)
    kg_store = KnowledgeGraphStore(kg_db)
    engine = MetricsEngine(exp_store, kg_store)
    yield engine, exp_store, kg_store
    exp_store.close()
    kg_store.close()
    for f in [exp_db, kg_db]:
        os.remove(f)


def test_record_exploration_metrics(setup):
    engine, exp_store, kg_store = setup
    kg_store._conn.execute(
        "INSERT INTO exploration_paths (path_id, root_url, target, strategy, status, step_count, pages_discovered, cases_generated, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("path_m_001", "http://test.com", "http://test.com", "deep", "completed", 10, 3, 5, "2026-06-30T00:00:00"),
    )
    kg_store._conn.commit()

    engine.record_exploration_metrics("path_m_001")

    metrics = exp_store.get_metric_trend("efficiency", days=1)
    assert len(metrics) >= 1
    assert metrics[0]["metric_value"] > 0


def test_get_dashboard_metrics(setup):
    engine, exp_store, _ = setup
    exp_store.save_metric("2026-06-30", "efficiency", 0.6, "web")
    exp_store.save_metric("2026-07-01", "efficiency", 0.7, "web")
    exp_store.save_metric("2026-06-30", "reuse_rate", 0.3, "web")

    dashboard = engine.get_dashboard_metrics(days=30)
    assert "efficiency_trend" in dashboard
    assert "latest_efficiency" in dashboard
    assert dashboard["latest_efficiency"] == 0.7
