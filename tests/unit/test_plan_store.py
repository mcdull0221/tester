"""Unit tests for PlanStore — test plan CRUD and status lifecycle."""
import pytest
import json
from pathlib import Path
from datetime import datetime, timezone

from src.storage.plan_store import PlanStore, STATUS_TRANSITIONS, VALID_PLAN_TYPES


@pytest.fixture
def temp_db_plan(tmp_path):
    """Create a temporary database for PlanStore tests."""
    db_path = tmp_path / "test_plans.db"
    store = PlanStore(str(db_path))
    yield store
    store.close_connection()


@pytest.fixture
def sample_case_ids():
    """Sample case IDs for test plans."""
    return ["TC-20250101-0001", "TC-20250101-0002", "TC-20250101-0003"]


class TestPlanStoreCRUD:
    """Core CRUD operations."""

    def test_insert_and_get(self, temp_db_plan, sample_case_ids):
        plan_id = temp_db_plan.insert(
            plan_name="每日冒烟测试",
            plan_type="冒烟测试",
            case_ids=sample_case_ids,
        )
        assert plan_id.startswith("PLAN-")

        plan = temp_db_plan.get(plan_id)
        assert plan is not None
        assert plan["plan_name"] == "每日冒烟测试"
        assert plan["plan_type"] == "冒烟测试"
        assert plan["case_ids"] == sample_case_ids
        assert plan["status"] == "待执行"
        assert plan["total_cases"] == 3

    def test_insert_defaults(self, temp_db_plan):
        plan_id = temp_db_plan.insert(plan_name="空计划")
        plan = temp_db_plan.get(plan_id)
        assert plan["plan_type"] == "自定义"
        assert plan["trigger_type"] == "手动"
        assert plan["case_ids"] == []
        assert plan["total_cases"] == 0

    def test_insert_invalid_plan_type(self, temp_db_plan):
        with pytest.raises(ValueError, match="Invalid plan_type"):
            temp_db_plan.insert(plan_name="Bad", plan_type="不存在的类型")

    def test_insert_invalid_trigger_type(self, temp_db_plan):
        with pytest.raises(ValueError, match="Invalid trigger_type"):
            temp_db_plan.insert(plan_name="Bad", trigger_type="魔法触发")

    def test_get_nonexistent(self, temp_db_plan):
        assert temp_db_plan.get("PLAN-20990101-999") is None

    def test_id_uniqueness(self, temp_db_plan):
        id1 = temp_db_plan.insert(plan_name="Plan A")
        id2 = temp_db_plan.insert(plan_name="Plan B")
        assert id1 != id2

    def test_id_format(self, temp_db_plan):
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        plan_id = temp_db_plan.insert(plan_name="Test")
        assert plan_id == f"PLAN-{today}-001"

    def test_id_sequence(self, temp_db_plan):
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        id1 = temp_db_plan.insert(plan_name="First")
        id2 = temp_db_plan.insert(plan_name="Second")
        id3 = temp_db_plan.insert(plan_name="Third")
        assert id1 == f"PLAN-{today}-001"
        assert id2 == f"PLAN-{today}-002"
        assert id3 == f"PLAN-{today}-003"


class TestPlanStoreList:
    """List and filter operations."""

    def test_list_all_empty(self, temp_db_plan):
        plans = temp_db_plan.list_all()
        assert plans == []

    def test_list_all_with_plans(self, temp_db_plan):
        temp_db_plan.insert(plan_name="Plan A")
        temp_db_plan.insert(plan_name="Plan B")
        plans = temp_db_plan.list_all()
        assert len(plans) == 2

    def test_list_filter_by_status(self, temp_db_plan):
        temp_db_plan.insert(plan_name="Plan A")  # default 待执行
        pid = temp_db_plan.insert(plan_name="Plan B")
        temp_db_plan.update_status(pid, "已关闭")

        pending = temp_db_plan.list_all(status="待执行")
        closed = temp_db_plan.list_all(status="已关闭")
        assert len(pending) == 1
        assert len(closed) == 1
        assert pending[0]["plan_name"] == "Plan A"
        assert closed[0]["plan_name"] == "Plan B"

    def test_list_filter_by_plan_type(self, temp_db_plan):
        temp_db_plan.insert(plan_name="Smoke", plan_type="冒烟测试")
        temp_db_plan.insert(plan_name="Full", plan_type="全量测试")

        smoke = temp_db_plan.list_all(plan_type="冒烟测试")
        assert len(smoke) == 1
        assert smoke[0]["plan_name"] == "Smoke"

    def test_list_respects_limit(self, temp_db_plan):
        for i in range(5):
            temp_db_plan.insert(plan_name=f"Plan {i}")
        plans = temp_db_plan.list_all(limit=2)
        assert len(plans) == 2

    def test_list_most_recent_first(self, temp_db_plan):
        temp_db_plan.insert(plan_name="Older")
        import time
        time.sleep(0.1)
        temp_db_plan.insert(plan_name="Newer")
        plans = temp_db_plan.list_all()
        assert plans[0]["plan_name"] == "Newer"
        assert plans[1]["plan_name"] == "Older"


class TestPlanStoreStatus:
    """Status lifecycle management."""

    def test_valid_transitions(self, temp_db_plan):
        plan_id = temp_db_plan.insert(plan_name="Status Test")

        # 待执行 → 执行中
        temp_db_plan.update_status(plan_id, "执行中")
        assert temp_db_plan.get(plan_id)["status"] == "执行中"

        # 执行中 → 已完成
        temp_db_plan.update_status(plan_id, "已完成")
        assert temp_db_plan.get(plan_id)["status"] == "已完成"

        # 已完成 → 待执行 (re-run)
        temp_db_plan.update_status(plan_id, "待执行")
        assert temp_db_plan.get(plan_id)["status"] == "待执行"

        # 待执行 → 已关闭
        temp_db_plan.update_status(plan_id, "已关闭")
        assert temp_db_plan.get(plan_id)["status"] == "已关闭"

    def test_invalid_transition(self, temp_db_plan):
        plan_id = temp_db_plan.insert(plan_name="Bad Transition")
        temp_db_plan.update_status(plan_id, "已关闭")

        # 已关闭 is terminal — no further transitions
        with pytest.raises(ValueError, match="Invalid status transition"):
            temp_db_plan.update_status(plan_id, "执行中")

    def test_transition_to_same_status(self, temp_db_plan):
        """Transition to same status should fail (not in allowed list)."""
        plan_id = temp_db_plan.insert(plan_name="Same Status")
        # 待执行 → 待执行 is not in allowed transitions
        with pytest.raises(ValueError):
            temp_db_plan.update_status(plan_id, "待执行")

    def test_close_convenience(self, temp_db_plan):
        plan_id = temp_db_plan.insert(plan_name="Close Me")
        temp_db_plan.close(plan_id)
        assert temp_db_plan.get(plan_id)["status"] == "已关闭"

    def test_update_status_nonexistent(self, temp_db_plan):
        with pytest.raises(ValueError, match="Plan not found"):
            temp_db_plan.update_status("PLAN-20990101-999", "执行中")


class TestPlanStoreCaseManagement:
    """Adding and removing cases from plans."""

    def test_add_cases(self, temp_db_plan, sample_case_ids):
        plan_id = temp_db_plan.insert(plan_name="Case Mgmt", case_ids=sample_case_ids[:1])
        temp_db_plan.add_cases(plan_id, sample_case_ids[1:])
        plan = temp_db_plan.get(plan_id)
        assert plan["case_ids"] == sample_case_ids
        assert plan["total_cases"] == 3

    def test_add_duplicate_cases(self, temp_db_plan, sample_case_ids):
        plan_id = temp_db_plan.insert(plan_name="No Dupes", case_ids=sample_case_ids)
        temp_db_plan.add_cases(plan_id, [sample_case_ids[0]])  # already exists
        plan = temp_db_plan.get(plan_id)
        assert plan["case_ids"] == sample_case_ids  # No duplicates
        assert plan["total_cases"] == 3

    def test_remove_cases(self, temp_db_plan, sample_case_ids):
        plan_id = temp_db_plan.insert(plan_name="Remove Test", case_ids=sample_case_ids)
        temp_db_plan.remove_cases(plan_id, [sample_case_ids[0]])
        plan = temp_db_plan.get(plan_id)
        assert plan["case_ids"] == sample_case_ids[1:]
        assert plan["total_cases"] == 2

    def test_remove_nonexistent_case(self, temp_db_plan, sample_case_ids):
        plan_id = temp_db_plan.insert(plan_name="No Error", case_ids=sample_case_ids)
        temp_db_plan.remove_cases(plan_id, ["TC-20990101-9999"])  # doesn't exist
        plan = temp_db_plan.get(plan_id)
        assert plan["case_ids"] == sample_case_ids  # unchanged

    def test_add_cases_nonexistent_plan(self, temp_db_plan):
        with pytest.raises(ValueError, match="Plan not found"):
            temp_db_plan.add_cases("PLAN-20990101-999", ["TC-xxx"])


class TestPlanStoreStats:
    """Statistics and summary operations."""

    def test_update_stats_basic(self, temp_db_plan):
        plan_id = temp_db_plan.insert(plan_name="Stats", case_ids=["TC-001", "TC-002", "TC-003"])
        temp_db_plan.update_stats(plan_id, total=3, passed=2, failed=1, skipped=0, duration_ms=5000)
        plan = temp_db_plan.get(plan_id)
        assert plan["total_cases"] == 3
        assert plan["passed_cases"] == 2
        assert plan["failed_cases"] == 1
        assert plan["skipped_cases"] == 0
        assert plan["last_run_duration_ms"] == 5000
        assert plan["last_run_at"] != ""

    def test_update_stats_partial(self, temp_db_plan):
        plan_id = temp_db_plan.insert(plan_name="Partial", case_ids=["TC-001"])
        # Only update passed count
        temp_db_plan.update_stats(plan_id, passed=1)
        plan = temp_db_plan.get(plan_id)
        assert plan["passed_cases"] == 1
        assert plan["failed_cases"] == 0  # unchanged
        assert plan["last_run_at"] != ""

    def test_get_summary(self, temp_db_plan):
        assert temp_db_plan.get_summary() == {
            "total_plans": 0,
            "pending": 0,
            "running": 0,
            "completed": 0,
            "closed": 0,
        }

        temp_db_plan.insert(plan_name="P1")
        p2 = temp_db_plan.insert(plan_name="P2")
        temp_db_plan.update_status(p2, "已关闭")

        summary = temp_db_plan.get_summary()
        assert summary["total_plans"] == 2
        assert summary["pending"] == 1
        assert summary["closed"] == 1

    def test_count(self, temp_db_plan):
        assert temp_db_plan.count() == 0
        temp_db_plan.insert(plan_name="A")
        temp_db_plan.insert(plan_name="B")
        assert temp_db_plan.count() == 2
        assert temp_db_plan.count(status="待执行") == 2
        assert temp_db_plan.count(status="已关闭") == 0


class TestPlanStoreCaseIdsJSON:
    """JSON serialization edge cases."""

    def test_case_ids_roundtrip(self, temp_db_plan):
        """Ensure case_ids JSON survives roundtrip."""
        case_ids = ["TC-001", "TC-002", "TC-003"]
        plan_id = temp_db_plan.insert(plan_name="JSON", case_ids=case_ids)
        plan = temp_db_plan.get(plan_id)
        assert plan["case_ids"] == case_ids

    def test_empty_case_ids(self, temp_db_plan):
        plan_id = temp_db_plan.insert(plan_name="Empty")
        plan = temp_db_plan.get(plan_id)
        assert plan["case_ids"] == []

    def test_case_ids_with_unicode(self, temp_db_plan):
        """Unicode in case IDs (edge case)."""
        case_ids = ["TC-登录-001", "TC-注册-002"]
        plan_id = temp_db_plan.insert(plan_name="Unicode", case_ids=case_ids)
        plan = temp_db_plan.get(plan_id)
        assert plan["case_ids"] == case_ids
