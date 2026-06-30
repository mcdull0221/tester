"""Tests for Phase 3: BM25 text search + keyword extraction."""
import os, sys
sys.path.insert(0, '.')
import pytest
from src.storage.experience_store import ExperienceStore
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from src.core.explorer.rule_engine import RuleEngine, extract_keywords


# ── Keyword extraction ────────────────────────────────────

def test_extract_keywords_chinese():
    kw = extract_keywords("点击表格的操作列中，找到第一个查看详情按钮")
    assert "点击" in kw
    assert "表格" in kw
    assert "详情" in kw
    # Stop words should be filtered
    assert "的" not in kw.split(",")


def test_extract_keywords_english():
    kw = extract_keywords("click the search button in the form")
    assert "click" in kw
    assert "search" in kw
    assert "button" in kw
    assert "the" not in kw.split(",")  # stop word


def test_extract_keywords_empty():
    assert extract_keywords("") == ""
    assert extract_keywords(None) == ""


# ── BM25 search ───────────────────────────────────────────

@pytest.fixture
def search_store():
    db = "data/test_rag_search.db"
    if os.path.exists(db):
        os.remove(db)
    store = ExperienceStore(db)
    yield store
    store.close()
    if os.path.exists(db):
        os.remove(db)


def test_search_rules_by_description(search_store):
    """Search should match tokens in description."""
    search_store.save_rule(
        "path_pattern", "list_page",
        "列表页最佳操作: 点击详情→筛选→搜索",
        keywords="列表页,点击,详情,筛选,搜索",
    )
    search_store.save_rule(
        "path_pattern", "form_page",
        "表单页操作: 填写输入框→提交",
        keywords="表单页,填写,输入框,提交",
    )

    # Search for "列表" should find list_page rule
    results = search_store.search_rules("列表")
    assert len(results) >= 1
    assert results[0]["page_pattern"] == "list_page"


def test_search_rules_by_keywords(search_store):
    """Search should match tokens in keywords column."""
    search_store.save_rule(
        "path_pattern", "detail_page",
        "详情页: 查看标签页内容",
        keywords="详情页,标签页,查看",
    )

    results = search_store.search_rules("标签页")
    assert len(results) >= 1
    assert "标签页" in results[0]["keywords"]


def test_search_rules_multi_token(search_store):
    """Search should match tokens in description or keywords."""
    search_store.save_rule(
        "path_pattern", "list_page",
        "列表页搜索功能: 输入关键词→点击搜索按钮",
        keywords="列表页,搜索,关键词,按钮",
    )
    search_store.save_rule(
        "action_sequence", "list_page",
        "列表页排序功能: 点击表头排序",
        keywords="列表页,排序,表头",
    )

    # "搜索" should match the first rule (via keywords)
    results = search_store.search_rules("搜索")
    assert len(results) >= 1
    assert any("搜索" in r.get("keywords", "") or "搜索" in r["description"] for r in results)


def test_search_rules_ranking(search_store):
    """Rules with more matching tokens should rank higher."""
    search_store.save_rule(
        "path_pattern", "list_page",
        "列表页搜索筛选功能",
        keywords="列表页,搜索,筛选",
    )
    search_store.save_rule(
        "action_sequence", "list_page",
        "列表页排序功能",
        keywords="列表页,排序",
    )

    # "列表页 搜索" should rank the first rule higher (2 tokens match vs 1)
    results = search_store.search_rules("列表页 搜索")
    assert len(results) >= 1
    assert "搜索" in results[0].get("keywords", "") or "搜索" in results[0]["description"]


def test_search_rules_empty_query(search_store):
    results = search_store.search_rules("")
    assert results == []


# ── RuleEngine integration ────────────────────────────────

@pytest.fixture
def rag_setup():
    exp_db = "data/test_rag_exp.db"
    kg_db = "data/test_rag_kg.db"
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


def test_retrieve_merges_type_and_text(rag_setup):
    """retrieve_rules should combine page_type match + text search."""
    engine, exp_store, _ = rag_setup
    # Save rules with different rule_types to avoid UNIQUE constraint
    exp_store.save_rule("path_pattern", "list_page", "列表页操作A", keywords="列表页,操作")
    exp_store.save_rule("path_pattern", "detail_page", "详情页操作B", keywords="详情页,标签")
    exp_store.save_rule("action_sequence", "list_page", "列表页搜索C", keywords="搜索,列表")

    # Search for list_page should find list rules + text matches
    rules = engine.retrieve_rules("list_page")
    assert len(rules) >= 2
    # list_page rules should be first
    assert rules[0]["page_pattern"] == "list_page"


def test_build_context_includes_keywords(rag_setup):
    """build_context_for_strategy should include keyword hints."""
    engine, exp_store, _ = rag_setup
    exp_store.save_rule(
        "path_pattern", "list_page",
        "列表页: 先筛选再搜索",
        keywords="列表页,筛选,搜索",
    )

    ctx = engine.build_context_for_strategy("list_page")
    assert "历史最佳实践" in ctx
    assert "筛选" in ctx
