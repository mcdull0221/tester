"""Unit tests for CaseStore — SQLite test case storage."""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from src.storage.case_store import CaseStore
from src.storage.case_model import TestCase, TestStep


class TestCaseStoreCRUD:
    """Core CRUD operations."""

    def test_insert_generates_id(self, temp_db):
        store = CaseStore(temp_db)
        case = TestCase(
            sub_function="登录测试",
            test_item="验证正确账号密码登录",
            priority="P0",
            preconditions="已有测试账号",
            test_steps=[TestStep(step=1, action="点击登录", expected="登录成功")],
            expected_result="登录成功",
        )
        case_id = store.insert(case)

        assert case_id.startswith("TC-")
        # TC-YYYYMMDD-NNNN = 16 chars
        assert len(case_id) >= 16
        store.close()

    def test_insert_preserves_fields(self, temp_db):
        store = CaseStore(temp_db)
        case = TestCase(
            sub_function="订单创建",
            test_item="验证新订单创建成功",
            priority="P1",
            preconditions="已登录系统",
            test_steps=[
                TestStep(step=1, action="点击新建订单", data="", expected="打开订单创建页"),
                TestStep(step=2, action="填写客户信息", data="测试客户", expected="客户信息已填"),
            ],
            expected_result="订单创建成功并返回订单详情",
            module_path="智能体自动化测试平台/订单管理/新建订单",
            tags="订单,冒烟测试",
            case_type="功能测试",
            status="启用",
            source_type="手工录入",
            review_status="已评审",
            version="v1.2",
            remark="这是一个测试用例",
        )
        case_id = store.insert(case)

        retrieved = store.get(case_id)
        assert retrieved is not None
        assert retrieved.sub_function == "订单创建"
        assert retrieved.test_item == "验证新订单创建成功"
        assert retrieved.priority == "P1"
        assert retrieved.module_path == "智能体自动化测试平台/订单管理/新建订单"
        assert retrieved.tags == "订单,冒烟测试"
        assert retrieved.status == "启用"
        assert retrieved.review_status == "已评审"
        assert retrieved.version == "v1.2"
        assert len(retrieved.test_steps) == 2
        assert retrieved.test_steps[0].action == "点击新建订单"
        store.close()

    def test_get_nonexistent(self, temp_db):
        store = CaseStore(temp_db)
        result = store.get("TC-99999999-9999")
        assert result is None
        store.close()

    def test_get_returns_dataclass(self, temp_db, sample_case):
        store = CaseStore(temp_db)
        store.insert(sample_case)
        result = store.get(sample_case.case_id)
        assert isinstance(result, TestCase)
        store.close()

    def test_update_modifies_fields(self, temp_db):
        store = CaseStore(temp_db)
        case = TestCase(
            sub_function="原始功能",
            test_item="原始测试项",
            priority="P2",
            preconditions="原始前置条件",
            test_steps=[TestStep(step=1, action="原始操作", expected="原始预期")],
            expected_result="原始结果",
        )
        case_id = store.insert(case)

        updated = TestCase(
            case_id=case_id,
            sub_function="更新功能",
            test_item="更新测试项",
            priority="P0",
            preconditions="更新前置条件",
            test_steps=[TestStep(step=1, action="更新操作", expected="更新预期")],
            expected_result="更新结果",
            status="禁用",
            review_status="已评审",
        )
        result = store.update(updated)
        assert result is True

        updated_case = store.get(case_id)
        assert updated_case.sub_function == "更新功能"
        assert updated_case.test_item == "更新测试项"
        assert updated_case.priority == "P0"
        assert updated_case.status == "禁用"
        assert updated_case.review_status == "已评审"
        store.close()

    def test_delete_soft(self, temp_db):
        store = CaseStore(temp_db)
        case = TestCase(
            sub_function="待删除功能",
            test_item="待删除测试项",
            priority="P3",
            preconditions="无",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="结果",
        )
        case_id = store.insert(case)

        result = store.delete(case_id)
        assert result is True

        deleted_case = store.get(case_id)
        assert deleted_case.status == "废弃"
        store.close()


class TestCaseStoreQuery:
    """Filtering and listing."""

    def test_list_all_returns_all_cases(self, temp_db, sample_cases):
        store = CaseStore(temp_db)
        for c in sample_cases:
            store.insert(c)

        results = store.list_all()
        assert len(results) == 3
        store.close()

    def test_list_all_with_status_filter(self, temp_db):
        store = CaseStore(temp_db)
        for status_val in ["启用", "启用", "禁用"]:
            case = TestCase(
                sub_function=f"过滤器{status_val}",
                test_item=f"测试{status_val}",
                priority="P2",
                preconditions="无",
                test_steps=[TestStep(step=1, action="操作", expected="结果")],
                expected_result="结果",
                status=status_val,
            )
            store.insert(case)

        active = store.list_all(status="启用")
        disabled = store.list_all(status="禁用")

        assert len(active) == 2
        assert len(disabled) == 1
        store.close()

    def test_list_all_with_priority_filter(self, temp_db, sample_cases):
        store = CaseStore(temp_db)
        for c in sample_cases:
            store.insert(c)

        p0 = store.list_all(priority="P0")
        p1 = store.list_all(priority="P1")

        assert len(p0) == 1
        assert len(p1) == 1
        assert p0[0].priority == "P0"
        store.close()

    def test_list_all_with_module_filter(self, temp_db, sample_cases):
        store = CaseStore(temp_db)
        for c in sample_cases:
            store.insert(c)

        results = store.list_all(module_path="智能体自动化测试平台/登录模块")
        assert len(results) == 3  # All sample cases have login module
        store.close()

    def test_list_all_with_limit(self, temp_db, sample_cases):
        store = CaseStore(temp_db)
        for c in sample_cases:
            store.insert(c)

        results = store.list_all(limit=2)
        assert len(results) == 2
        store.close()

    def test_list_all_review_filter(self, temp_db):
        store = CaseStore(temp_db)
        for review_status in ["待评审", "已评审", "待评审"]:
            case = TestCase(
                sub_function="评审测试",
                test_item=f"测试{review_status}",
                priority="P2",
                preconditions="无",
                test_steps=[TestStep(step=1, action="操作", expected="结果")],
                expected_result="结果",
                review_status=review_status,
            )
            store.insert(case)

        pending = store.list_all(review_status="待评审")
        reviewed = store.list_all(review_status="已评审")

        assert len(pending) == 2
        assert len(reviewed) == 1
        store.close()

    def test_get_by_module_returns_cases(self, temp_db):
        store = CaseStore(temp_db)
        for i in range(3):
            case = TestCase(
                sub_function=f"模块A功能{i}",
                test_item=f"模块A测试项{i}",
                priority="P2",
                preconditions="无",
                test_steps=[TestStep(step=1, action="操作", expected="结果")],
                expected_result="结果",
                module_path="模块A",
            )
            store.insert(case)
        # Add one in different module
        case_b = TestCase(
            sub_function="模块B功能",
            test_item="模块B测试项",
            priority="P2",
            preconditions="无",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="结果",
            module_path="模块B",
        )
        store.insert(case_b)

        mod_a = store.get_by_module("模块A")
        mod_b = store.get_by_module("模块B")
        mod_c = store.get_by_module("模块C")

        assert len(mod_a) == 3
        assert len(mod_b) == 1
        assert len(mod_c) == 0
        store.close()


class TestCaseStoreStats:
    """Statistics and counting."""

    def test_count_all(self, temp_db, sample_cases):
        store = CaseStore(temp_db)
        for c in sample_cases:
            store.insert(c)

        assert store.count() == 3
        store.close()

    def test_count_with_status(self, temp_db):
        store = CaseStore(temp_db)
        for status_val in ["启用", "启用", "禁用", "废弃"]:
            case = TestCase(
                sub_function="统计测试",
                test_item=f"测试{status_val}",
                priority="P2",
                preconditions="无",
                test_steps=[TestStep(step=1, action="操作", expected="结果")],
                expected_result="结果",
                status=status_val,
            )
            store.insert(case)

        assert store.count(status="启用") == 2
        assert store.count(status="禁用") == 1
        assert store.count(status="废弃") == 1
        store.close()

    def test_update_execution_stats(self, temp_db):
        store = CaseStore(temp_db)
        case = TestCase(
            sub_function="统计更新测试",
            test_item="执行统计更新",
            priority="P2",
            preconditions="无",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="结果",
        )
        case_id = store.insert(case)

        now = datetime.now(timezone.utc).isoformat()
        store.update_execution_stats(case_id, now, "Chromium-headless", True)
        store.update_execution_stats(case_id, now, "Chromium-headless", True)
        store.update_execution_stats(case_id, now, "Chromium-headless", False)

        updated = store.get(case_id)
        assert updated.exec_count == 3
        assert updated.pass_count == 2
        assert updated.fail_count == 1
        assert updated.last_exec_env == "Chromium-headless"
        assert updated.last_exec_at is not None
        store.close()

    def test_update_actual_result(self, temp_db):
        store = CaseStore(temp_db)
        case = TestCase(
            sub_function="结果更新测试",
            test_item="实际结果更新",
            priority="P2",
            preconditions="无",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="预期",
        )
        case_id = store.insert(case)

        store.update_actual_result(case_id, "与预期一致", True)

        updated = store.get(case_id)
        assert updated.actual_result == "与预期一致"
        store.close()


class TestCaseStoreExport:
    """Excel export functionality."""

    def test_export_creates_file(self, temp_db, sample_cases):
        store = CaseStore(temp_db)
        for c in sample_cases:
            store.insert(c)

        output = Path(tempfile.gettempdir()) / "test_export_cases.xlsx"
        count = store.export_to_excel(str(output))

        assert count == 3
        assert output.exists()
        assert output.stat().st_size > 0
        output.unlink()  # Cleanup
        store.close()

    def test_export_empty_store(self, temp_db):
        store = CaseStore(temp_db)
        output = Path(tempfile.gettempdir()) / "test_export_empty.xlsx"
        count = store.export_to_excel(str(output))

        assert count == 0
        assert output.exists()
        output.unlink()
        store.close()


class TestCaseStoreEdgeCases:
    """Edge cases and error handling."""

    def test_insert_with_empty_steps(self, temp_db):
        store = CaseStore(temp_db)
        case = TestCase(
            sub_function="无步骤测试",
            test_item="空步骤测试项",
            priority="P3",
            preconditions="无",
            test_steps=[],
            expected_result="直接验证",
        )
        case_id = store.insert(case)
        result = store.get(case_id)
        assert result is not None
        assert len(result.test_steps) == 0
        store.close()

    def test_insert_duplicate_case_id(self, temp_db):
        store = CaseStore(temp_db)
        case1 = TestCase(
            case_id="TC-CUSTOM-001",
            sub_function="功能1",
            test_item="测试1",
            priority="P2",
            preconditions="无",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="结果",
        )
        store.insert(case1)

        case2 = TestCase(
            case_id="TC-CUSTOM-001",
            sub_function="功能2",
            test_item="测试2",
            priority="P2",
            preconditions="无",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="结果",
        )
        with pytest.raises(Exception):
            store.insert(case2)
        store.close()

    def test_long_text_fields(self, temp_db):
        store = CaseStore(temp_db)
        long_text = "A" * 5000
        case = TestCase(
            sub_function=long_text[:100],
            test_item="长文本测试",
            priority="P2",
            preconditions=long_text,
            test_steps=[TestStep(step=1, action=long_text, data=long_text, expected=long_text)],
            expected_result=long_text,
            remark=long_text,
        )
        case_id = store.insert(case)
        result = store.get(case_id)
        assert result is not None
        assert len(result.preconditions) == 5000
        assert len(result.remark) == 5000
        store.close()

    def test_special_characters_in_fields(self, temp_db):
        store = CaseStore(temp_db)
        special = "测试'\"<>&\n\t\r特殊字符"
        case = TestCase(
            sub_function=special,
            test_item=special,
            priority="P2",
            preconditions=special,
            test_steps=[TestStep(step=1, action=special, data=special, expected=special)],
            expected_result=special,
            tags="标签1,标签'2\",标签<3>",
        )
        case_id = store.insert(case)
        result = store.get(case_id)
        assert result.sub_function == special
        assert "标签1" in result.tags
        store.close()
