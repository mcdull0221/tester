"""Tests for ExperimentStore."""
import pytest
import tempfile
import os
from src.storage.experiment_store import ExperimentStore


@pytest.fixture
def store():
    db = tempfile.mktemp(suffix=".db")
    s = ExperimentStore(db_path=db)
    yield s
    s.close()
    os.unlink(db)


class TestExecutionRuns:
    def test_create_run(self, store):
        run_id = store.create_run(module="device", url="https://example.com")
        assert run_id > 0

    def test_update_run(self, store):
        run_id = store.create_run(module="device", url="https://example.com")
        store.update_run(run_id, total_cases=10, passed=8, failed=2, status="completed")
        run = store.get_run(run_id)
        assert run["total_cases"] == 10
        assert run["passed"] == 8
        assert run["status"] == "completed"

    def test_list_runs(self, store):
        store.create_run(module="device", url="https://a.com")
        store.create_run(module="order", url="https://b.com")
        runs = store.list_runs()
        assert len(runs) == 2


class TestExecutionSteps:
    def test_add_step(self, store):
        run_id = store.create_run(module="device", url="https://example.com")
        step_id = store.add_step(run_id, case_name="test1", priority="P0",
                                 step_num=1, action="click", target="btn",
                                 expected="ok", executed=True, passed=True)
        assert step_id > 0

    def test_get_steps_for_run(self, store):
        run_id = store.create_run(module="device", url="https://example.com")
        store.add_step(run_id, case_name="c1", priority="P0", step_num=1,
                       action="click", target="btn", expected="ok", executed=True, passed=True)
        store.add_step(run_id, case_name="c1", priority="P0", step_num=2,
                       action="fill", target="input", expected="done", executed=True, passed=False)
        steps = store.get_steps_for_run(run_id)
        assert len(steps) == 2
        assert steps[0]["passed"] is True
        assert steps[1]["passed"] is False


class TestPageSnapshots:
    def test_upsert_snapshot(self, store):
        store.upsert_snapshot(url="https://example.com", title="test",
                              element_count=10, screenshot_path="/tmp/test.png",
                              page_hash="abc123")
        snap = store.get_snapshot("https://example.com")
        assert snap is not None
        assert snap["title"] == "test"

    def test_compare_snapshots(self, store):
        store.upsert_snapshot(url="https://example.com", title="old",
                              element_count=10, screenshot_path="/tmp/old.png",
                              page_hash="old_hash")
        changes = store.compare_snapshot("https://example.com",
                                          title="new", element_count=15,
                                          page_hash="new_hash")
        assert len(changes) > 0
        assert any(c["change_type"] == "title_changed" for c in changes)


class TestPatterns:
    def test_add_pattern(self, store):
        pid = store.add_pattern(pattern_type="selector_fallback", description="desc",
                                page_url="https://example.com", frequency=5)
        assert pid > 0

    def test_get_patterns_for_page(self, store):
        store.add_pattern(pattern_type="t", description="d1", page_url="https://a.com", frequency=3)
        store.add_pattern(pattern_type="t", description="d2", page_url="https://b.com", frequency=1)
        patterns = store.get_patterns_for_page("https://a.com")
        assert len(patterns) == 1

    def test_increment_pattern(self, store):
        pid = store.add_pattern(pattern_type="t", description="d", page_url="https://a.com", frequency=1)
        store.increment_pattern(pid)
        p = store.get_pattern(pid)
        assert p["frequency"] == 2


class TestBugs:
    def test_add_and_get_bugs(self, store):
        bug_id = store.add_bug(title="bug1", severity="major",
                               page_url="https://example.com", description="desc")
        bugs = store.get_bugs_for_page("https://example.com")
        assert len(bugs) == 1
        assert bugs[0]["title"] == "bug1"
