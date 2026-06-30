"""Tests for ExperienceExtractor — 探索后经验提取。"""
import os, sys, json
sys.path.insert(0, '.')
import pytest
from src.storage.experience_store import ExperienceStore
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from src.core.explorer.rule_engine import RuleEngine
from src.core.explorer.experience_extractor import ExperienceExtractor


@pytest.fixture
def setup():
    exp_db = "data/test_extractor_exp.db"
    kg_db = "data/test_extractor_kg.db"
    for f in [exp_db, kg_db]:
        if os.path.exists(f):
            os.remove(f)
    exp_store = ExperienceStore(exp_db)
    kg_store = KnowledgeGraphStore(kg_db)
    rule_engine = RuleEngine(exp_store, kg_store)
    extractor = ExperienceExtractor(rule_engine, exp_store, kg_store)
    yield extractor, exp_store, kg_store, rule_engine
    exp_store.close()
    kg_store.close()
    for f in [exp_db, kg_db]:
        os.remove(f)


def test_analyze_path_extracts_rules(setup):
    extractor, exp_store, kg_store, _ = setup
    kg_store._conn.execute(
        "INSERT INTO exploration_paths (path_id, root_url, target, strategy, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        ("path_exp_001", "http://test.com", "http://test.com", "deep", "completed", "2026-06-30T00:00:00"),
    )
    for i, (action, success) in enumerate([
        ("点击详情", 1), ("标签切换", 1), ("向下滚动", 1),
    ], 1):
        kg_store._conn.execute(
            "INSERT INTO exploration_steps (path_id, step_number, from_url, to_url, action, element_text, success) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("path_exp_001", i, "http://test.com/list", "http://test.com/detail", "aiAct", action, success),
        )
    kg_store._conn.commit()

    result = extractor.analyze_path("path_exp_001")
    assert result is not None
    assert "rules_extracted" in result
    assert result["rules_extracted"] >= 1
    assert "quality_score" in result
    assert result["quality_score"] > 0


def test_analyze_path_saves_summary(setup):
    extractor, exp_store, kg_store, _ = setup
    kg_store._conn.execute(
        "INSERT INTO exploration_paths (path_id, root_url, target, strategy, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        ("path_exp_002", "http://test.com", "http://test.com", "broad", "completed", "2026-06-30T00:00:00"),
    )
    for i in range(1, 4):
        kg_store._conn.execute(
            "INSERT INTO exploration_steps (path_id, step_number, from_url, to_url, action, element_text, success) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("path_exp_002", i, "http://test.com", "http://test.com/page", "aiAct", f"action_{i}", 1),
        )
    kg_store._conn.commit()

    extractor.analyze_path("path_exp_002")
    summaries = exp_store._conn.execute(
        "SELECT * FROM experience_summaries WHERE path_id = ?",
        ("path_exp_002",),
    ).fetchall()
    assert len(summaries) == 1
