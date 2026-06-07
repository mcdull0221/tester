"""Integration tests for the execution flow and import flow."""
import pytest
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from src.storage.case_store import CaseStore
from src.storage.execution_store import ExecutionStore
from src.storage.defect_store import DefectStore
from src.storage.case_model import TestCase, TestStep, StepResult, ExecutionResult


class TestExecutionFlow:
    """End-to-end execution flow: store -> execute -> record -> verify."""

    def test_full_execution_flow_pass(self, temp_db):
        """Simulate a passing execution: case -> execute -> store record -> verify stats."""
        case_store = CaseStore(temp_db)

        # 1. Create a test case
        case_id = case_store.insert(TestCase(
            sub_function="集成测试-执行流",
            test_item="通过流程验证执行记录存储",
            priority="P0",
            preconditions="已登录",
            test_steps=[
                TestStep(step=1, action="打开页面", data="http://example.com",
                        expected="页面显示"),
                TestStep(step=2, action="点击按钮", data="", expected="响应正确"),
            ],
            expected_result="操作成功",
        ))

        # 2. Simulate execution (normally done by WebTestRunner)
        exec_store = ExecutionStore(temp_db)
        result = ExecutionResult(
            case_id=case_id,
            result="通过",
            step_results=[
                StepResult(step=1, result="通过", duration_ms=1200),
                StepResult(step=2, result="通过", duration_ms=800),
            ],
            fail_reason="",
            duration_ms=2500,
            self_heal_events=0,
        )

        exec_id = exec_store.insert_from_result(
            result,
            exec_env="Chromium-headless/1920x1080",
            exec_by="integration_test",
            session_id="INTEG-SESSION-001",
        )

        # 3. Update case statistics
        now = datetime.now(timezone.utc).isoformat()
        case_store.update_execution_stats(case_id, now, "Chromium-headless", True)
        case_store.update_actual_result(case_id, "与预期一致", True)

        # 4. Verify execution record
        exec_record = exec_store.get(exec_id)
        assert exec_record is not None
        assert exec_record["case_id"] == case_id
        assert exec_record["exec_result"] == "通过"
        assert exec_record["exec_by"] == "integration_test"

        # 5. Verify case stats updated
        case = case_store.get(case_id)
        assert case.exec_count == 1
        assert case.pass_count == 1
        assert case.fail_count == 0
        assert case.last_exec_env == "Chromium-headless"
        assert case.actual_result == "与预期一致"

        case_store.close()
        exec_store.close()

    def test_full_execution_flow_fail_with_defect(self, temp_db):
        """Simulate a failing execution that creates a defect."""
        case_store = CaseStore(temp_db)

        # 1. Create test case
        case_id = case_store.insert(TestCase(
            sub_function="集成测试-失败流",
            test_item="失败流程验证缺陷自动创建",
            priority="P1",
            preconditions="无",
            test_steps=[
                TestStep(step=1, action="操作1", expected="预期1"),
                TestStep(step=2, action="操作2", expected="预期2"),
            ],
            expected_result="所有操作成功",
        ))

        # 2. Simulate failed execution
        exec_store = ExecutionStore(temp_db)
        result = ExecutionResult(
            case_id=case_id,
            result="失败",
            step_results=[
                StepResult(step=1, result="通过", duration_ms=500),
                StepResult(step=2, result="失败", error="元素定位失败: 提交按钮",
                          duration_ms=3000),
            ],
            fail_reason="步骤2: 元素定位失败: 提交按钮",
            duration_ms=5000,
            self_heal_events=1,
        )

        exec_id = exec_store.insert_from_result(
            result,
            exec_env="test",
            exec_by="integration_test",
            session_id="INTEG-SESSION-002",
        )

        # 3. Auto-create defect on failure (like run.py does)
        defect_store = DefectStore(temp_db)
        bug_id = defect_store.insert(
            bug_title=f"[自动] {case_id} 执行失败: 失败流程验证缺陷自动创建",
            severity="一般",
            priority="P1",
            description=f"执行ID: {exec_id}\n失败原因: {result.fail_reason}\n"
                       f"步骤: 2步, 自愈触发: 1次",
            case_id=case_id,
            exec_id=exec_id,
            module_path="",
        )
        exec_store.link_bug(exec_id, bug_id)

        # 4. Update case stats
        now = datetime.now(timezone.utc).isoformat()
        case_store.update_execution_stats(case_id, now, "test", False)

        # 5. Verify
        case = case_store.get(case_id)
        assert case.exec_count == 1
        assert case.pass_count == 0
        assert case.fail_count == 1

        exec_record = exec_store.get(exec_id)
        assert exec_record["bug_id"] == bug_id
        assert exec_record["exec_result"] == "失败"

        bug = defect_store.get(bug_id)
        assert bug is not None
        assert bug["case_id"] == case_id
        assert bug["status"] == "新建"

        case_store.close()
        exec_store.close()
        defect_store.close()


class TestImportFlow:
    """Integration: import -> store -> verify."""

    def test_excel_import_to_store(self, temp_db):
        """Simulate Excel import flow and verify data in CaseStore."""
        from scripts.import_excel_cases import import_excel
        import openpyxl
        import tempfile

        # Create a test Excel file
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "测试用例"

        # Headers
        headers = ["用例编号", "模块路径", "子功能", "测试项", "测试优先级",
                   "前置条件", "测试步骤", "预期结果", "用例类型", "标签"]
        for col, h in enumerate(headers, 1):
            ws.cell(row=1, column=col, value=h)

        # Data rows
        data = [
            ["", "订单模块 > 创建订单", "订单创建", "新建普通订单", "P0",
             "已登录且有商品在购物车",
             "1. 点击创建订单 | | 进入订单创建页\n2. 填写收货地址 | 北京市朝阳区 | 地址已保存\n3. 点击提交 | | 订单创建成功",
             "订单状态变为待支付", "功能测试", "订单,冒烟"],
            ["", "订单模块 > 订单查询", "订单列表", "按状态筛选订单", "P1",
             "已有多个不同状态订单",
             "1. 打开订单列表 | | 显示所有订单\n2. 选择状态筛选-待发货 | 待发货 | 列表只显示待发货订单",
             "筛选结果正确", "功能测试", "订单,查询"],
        ]
        for row_idx, row_data in enumerate(data, 2):
            for col_idx, value in enumerate(row_data, 1):
                ws.cell(row=row_idx, column=col_idx, value=value)

        tmp_file = Path(tempfile.gettempdir()) / "test_import_cases.xlsx"
        wb.save(str(tmp_file))

        # Import
        count = import_excel(str(tmp_file), db_path=temp_db)
        assert count == 2

        # Verify in CaseStore
        store = CaseStore(temp_db)
        cases = store.list_all()
        assert len(cases) == 2

        # Check first case
        case1 = store.get(cases[0].case_id)
        assert case1.module_path == "订单模块/创建订单"  # Normalized from "订单模块 > 创建订单"
        assert case1.priority == "P0"
        assert len(case1.test_steps) == 3
        assert case1.source_type == "Excel导入"
        assert case1.review_status == "待评审"

        # Check tags
        assert "订单" in case1.tags

        store.close()
        tmp_file.unlink(missing_ok=True)

    def test_import_deduplication(self, temp_db):
        """Verify duplicate case_ids are rejected."""
        store = CaseStore(temp_db)
        case_id = store.insert(TestCase(
            case_id="TC-DUP-001",
            sub_function="去重测试",
            test_item="原始用例",
            priority="P2",
            preconditions="",
            test_steps=[TestStep(step=1, action="操作", expected="结果")],
            expected_result="",
        ))

        # Try inserting duplicate
        with pytest.raises(Exception):
            store.insert(TestCase(
                case_id="TC-DUP-001",
                sub_function="去重测试2",
                test_item="重复用例",
                priority="P2",
                preconditions="",
                test_steps=[TestStep(step=1, action="操作", expected="结果")],
                expected_result="",
            ))

        # Only one should exist
        assert store.count() == 1
        store.close()
