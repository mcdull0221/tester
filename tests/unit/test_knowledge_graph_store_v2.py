"""Tests for KnowledgeGraphStore v2 extensions: tree, paths, coverage."""
import json
import os
import tempfile

import pytest

from src.storage.knowledge_graph_store import KnowledgeGraphStore


@pytest.fixture
def store():
    db = tempfile.mktemp(suffix=".db")
    s = KnowledgeGraphStore(db_path=db)
    yield s
    s.close()
    os.unlink(db)


# ── upsert_page_node ──────────────────────────────────────────────────

class TestUpsertPageNode:
    def test_insert_new_node(self, store):
        store.upsert_page_node(
            url="https://example.com/home", page_type="home",
            title="首页", elements_json='[{"tag":"div"}]', depth=0,
        )
        node = store.get_page_node_by_url_type("https://example.com/home", "home")
        assert node is not None
        assert node["title"] == "首页"
        assert node["url"] == "https://example.com/home"
        assert node["page_type"] == "home"

    def test_upsert_same_key_updates(self, store):
        url, pt = "https://example.com/list", "list"
        store.upsert_page_node(url, pt, title="V1", depth=0)
        store.upsert_page_node(url, pt, title="V2", depth=2)
        nodes = store.list_all_page_nodes_v2()
        assert len(nodes) == 1
        assert nodes[0]["title"] == "V2"
        assert nodes[0]["depth"] == 2

    def test_different_page_type_coexists(self, store):
        url = "https://example.com/x"
        store.upsert_page_node(url, "home", title="H")
        store.upsert_page_node(url, "list", title="L")
        nodes = store.list_all_page_nodes_v2()
        assert len(nodes) == 2

    def test_mark_page_visited(self, store):
        store.upsert_page_node("https://a.com", "page", title="A")
        store.mark_page_visited("https://a.com", "page")
        node = store.get_page_node_by_url_type("https://a.com", "page")
        assert node["visited"] == 1

    def test_add_elements_to_page(self, store):
        store.upsert_page_node("https://b.com", "form", title="B")
        elems = json.dumps([{"tag": "input", "text": "用户名"}])
        store.add_elements_to_page("https://b.com", "form", elems)
        node = store.get_page_node_by_url_type("https://b.com", "form")
        parsed = json.loads(node["elements_json"])
        assert parsed[0]["text"] == "用户名"


# ── list_page_tree ────────────────────────────────────────────────────

class TestListPageTree:
    def test_tree_structure(self, store):
        root = "https://example.com"
        store.upsert_page_node(root, "home", title="Home")
        store.upsert_page_node(root + "/list", "list", title="List")
        store.add_navigation_edge(root, root + "/list", "nav:列表")
        tree = store.list_page_tree(root)
        assert tree["root_url"] == root
        assert len(tree["nodes"]) >= 2
        assert len(tree["edges"]) >= 1


# ── Exploration paths ─────────────────────────────────────────────────

class TestExplorationPaths:
    def test_create_and_record(self, store):
        pid = store.create_exploration_path("https://example.com", "探索全站")
        assert pid.startswith("path_")
        store.record_step(pid, {
            "step_number": 1,
            "from_url": "https://example.com",
            "to_url": "https://example.com/list",
            "action": "click",
            "element_text": "列表",
            "success": 1,
        })
        steps = store.get_path_steps(pid)
        assert len(steps) == 1
        assert steps[0]["action"] == "click"

    def test_finish_path(self, store):
        pid = store.create_exploration_path("https://example.com", "目标")
        store.finish_path(pid, {
            "step_count": 5,
            "pages_discovered": 8,
            "pages_deep_explored": 6,
            "cases_generated": 12,
            "coverage_pct": 75.0,
        })
        tree = store.get_path_tree("https://example.com")
        assert len(tree) == 1
        assert tree[0]["status"] == "finished"
        assert tree[0]["coverage_pct"] == 75.0

    def test_multiple_steps_ordering(self, store):
        pid = store.create_exploration_path("https://a.com", "target")
        for i in range(3):
            store.record_step(pid, {"step_number": i + 1, "action": f"act_{i}"})
        steps = store.get_path_steps(pid)
        assert [s["step_number"] for s in steps] == [1, 2, 3]


# ── Coverage computation ──────────────────────────────────────────────

class TestCoverage:
    def test_empty_returns_zero(self, store):
        assert store.compute_coverage("https://none.com") == 0.0

    def test_partial_coverage(self, store):
        urls = [("https://a.com", "home"), ("https://b.com", "list"),
                ("https://c.com", "form")]
        for u, pt in urls:
            store.upsert_page_node(u, pt, title=pt)
        store.mark_page_visited("https://a.com", "home")
        store.mark_page_visited("https://b.com", "list")
        cov = store.compute_coverage("https://a.com")
        assert cov == pytest.approx(66.67, abs=0.01)

    def test_full_coverage(self, store):
        for i in range(5):
            store.upsert_page_node(f"https://{i}.com", "p", title=str(i))
            store.mark_page_visited(f"https://{i}.com", "p")
        assert store.compute_coverage("https://0.com") == 100.0


# ── Test case status tracking ─────────────────────────────────────────

class TestTestCaseStatus:
    def test_add_with_status(self, store):
        cid = store.add_test_case_v2(
            name="登录测试", priority="P0", source="exploration",
            steps_json="[]", status="pending", path_id="path_xxx",
        )
        cases = store.list_test_cases_by_status("pending")
        assert len(cases) == 1
        assert cases[0]["id"] == cid

    def test_update_status(self, store):
        cid = store.add_test_case_v2(
            name="支付测试", priority="P1", source="exploration",
            steps_json="[]", status="pending", path_id="path_yyy",
        )
        store.update_test_case_status(cid, "passed")
        pending = store.list_test_cases_by_status("pending")
        passed = store.list_test_cases_by_status("passed")
        assert len(pending) == 0
        assert len(passed) == 1

    def test_stats_by_path(self, store):
        pid = "path_stat"
        store.add_test_case_v2("T1", "P0", "e", "[]", path_id=pid, status="pending")
        store.add_test_case_v2("T2", "P0", "e", "[]", path_id=pid, status="passed")
        store.add_test_case_v2("T3", "P1", "e", "[]", path_id=pid, status="passed")
        stats = store.get_test_case_stats(pid)
        assert stats["pending"] == 1
        assert stats["passed"] == 2
        assert stats["total"] == 3
