"""Tests for RuleEngine — 规则提取和检索。"""
import os, sys, json
sys.path.insert(0, '.')
import pytest
from src.storage.experience_store import ExperienceStore
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from src.core.explorer.rule_engine import RuleEngine


@pytest.fixture
def setup():
    exp_db = "data/test_rule_engine_exp.db"
    kg_db = "data/test_rule_engine_kg.db"
    for f in [exp_db, kg_db]:
        if os.path.exists(f):
            os.remove(f)
    exp_store = ExperienceStore(exp_db)
    kg_store = KnowledgeGraphStore(kg_db)
    engine = RuleEngine(exp_store, kg_store)
    yield engine, exp_store, kg_store
    exp_store.close()
    kg_store.close()
    for f in [exp_db, kg_db]:
        os.remove(f)


def test_extract_rules_from_path(setup):
    engine, exp_store, kg_store = setup
    kg_store._conn.execute(
        "INSERT INTO exploration_paths (path_id, root_url, target, strategy, status, created_at) VALUES (?, ?, ?, ?, ?, ?)",
        ("path_test_001", "http://test.com", "http://test.com", "deep", "completed", "2026-06-30T00:00:00"),
    )
    for i, (action, success) in enumerate([
        ("点击详情", 1), ("筛选下拉", 1), ("搜索输入", 1), ("向下滚动", 0),
    ], 1):
        kg_store._conn.execute(
            "INSERT INTO exploration_steps (path_id, step_number, from_url, to_url, action, element_text, success) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("path_test_001", i, "http://test.com/list", "http://test.com/detail", "aiAct", action, success),
        )
    kg_store._conn.commit()

    rules = engine.extract_rules_from_path("path_test_001")
    assert len(rules) >= 1
    assert any("点击详情" in r["description"] or "筛选" in r["description"] for r in rules)


def test_retrieve_rules_for_page(setup):
    engine, exp_store, kg_store = setup
    exp_store.save_rule("path_pattern", "list_page", "列表页最佳操作", "[]")
    exp_store.increment_rule_hit("list_page")
    exp_store.increment_rule_hit("list_page")

    rules = engine.retrieve_rules("list_page")
    assert len(rules) >= 1
    assert rules[0]["hit_count"] >= 2


def test_build_context_for_strategy(setup):
    engine, exp_store, kg_store = setup
    exp_store.save_rule("path_pattern", "list_page", "列表页: 先筛选再搜索", "[]")

    ctx = engine.build_context_for_strategy("list_page")
    assert "列表页" in ctx
    assert "历史最佳实践" in ctx


def test_build_context_empty(setup):
    engine, _, _ = setup
    ctx = engine.build_context_for_strategy("unknown_page_type")
    assert ctx == ""
