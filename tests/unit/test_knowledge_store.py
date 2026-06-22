"""Test KnowledgeGraphStore enhancements."""
import tempfile
import os
import pytest
from src.storage.knowledge_graph_store import KnowledgeGraphStore


@pytest.fixture
def store():
    db = tempfile.mktemp(suffix=".db")
    s = KnowledgeGraphStore(db_path=db)
    yield s
    s.close()
    try:
        os.unlink(db)
    except PermissionError:
        pass


def test_interaction_cache_table(store):
    """interaction_cache table exists and supports CRUD."""
    store.update_interaction_cache(
        platform="web",
        page_signature="web:/order/{id}",
        action_desc="点击提交按钮",
        locator_hint="#submit-btn",
        strategy="aiTap",
        success=True,
    )

    hint = store.get_cached_hint("web", "web:/order/{id}", "点击提交按钮")
    assert hint is not None
    assert hint["locator_hint"] == "#submit-btn"
    assert hint["strategy"] == "aiTap"


def test_interaction_patterns_table(store):
    """interaction_patterns table exists and supports CRUD."""
    store.update_interaction_pattern(
        platform="web",
        component_type="date_picker",
        recommended_strategy="aiTap + scroll",
        success_rate=0.95,
    )

    pattern = store.get_pattern("web", "date_picker")
    assert pattern is not None
    assert pattern["recommended_strategy"] == "aiTap + scroll"


def test_test_executions_table(store):
    """test_executions table exists with new fields."""
    exec_id = store.create_execution(
        case_id=1,
        run_id="run-001",
        platform="web",
        adapter_target="https://example.com",
    )
    assert exec_id > 0

    store.update_execution(
        exec_id=exec_id,
        status="passed",
        step_count=50,
        vl_call_count=150,
        cache_hit_count=30,
        vl_cost_estimated=1.5,
    )

    execution = store.get_execution(exec_id)
    assert execution["status"] == "passed"
    assert execution["vl_call_count"] == 150