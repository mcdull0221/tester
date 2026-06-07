#!/usr/bin/env python
"""Phase 5 Demo Seed Script.

Creates a complete demonstration of the defect lifecycle:
  1. Creates a test plan with 2 cases
  2. Executes them concurrently
  3. Diagnoses any failures
  4. Auto-creates defects
  5. Demonstrates Feishu notification (no-op if unconfigured)
  6. Demonstrates acceptance verification

Usage:
    python scripts/seed_phase5_demo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv
load_dotenv(override=True)

from datetime import datetime, timezone
from uuid import uuid4
from loguru import logger

from src.storage.case_store import CaseStore
from src.storage.plan_store import PlanStore
from src.storage.defect_store import DefectStore
from src.storage.execution_store import ExecutionStore
from src.storage.case_model import TestCase, TestStep
from src.drivers.pokb import PageObjectKB


def seed_demo():
    """Run the Phase 5 end-to-end demo."""
    db_path = "data/platform.db"

    print("=" * 60)
    print("  Phase 5: 批量执行 + 缺陷闭环 Demo")
    print("=" * 60)

    # ── Step 1: Seed test cases ──────────────────────────
    print("\n[1/7] 创建演示用例...")
    case_store = CaseStore(db_path)

    case1 = TestCase(
        case_id="",
        sub_function="登录页面",
        test_item="验证登录按钮可见",
        priority="P0",
        preconditions="浏览器已打开登录页面",
        test_steps=[TestStep(step=1, action="打开登录页面",
                            data="https://app.example.com/#/auth/login",
                            expected="页面包含登录表单")],
        expected_result="登录按钮可见且可点击",
        module_path="智能体自动化测试平台/Phase5 Demo/登录模块",
    )
    tc1 = case_store.insert(case1)

    case2 = TestCase(
        case_id="",
        sub_function="登录页面",
        test_item="验证用户名输入框存在",
        priority="P0",
        preconditions="浏览器已打开登录页面",
        test_steps=[TestStep(step=1, action="打开登录页面",
                            data="https://app.example.com/#/auth/login",
                            expected="页面包含用户名输入框")],
        expected_result="用户名输入框可见",
        module_path="智能体自动化测试平台/Phase5 Demo/登录模块",
    )
    tc2 = case_store.insert(case2)

    print(f"  创建用例: {tc1}, {tc2}")
    case_store.close()

    # ── Step 2: Create test plan ─────────────────────────
    print("\n[2/7] 创建测试计划...")
    plan_store = PlanStore(db_path)
    plan_id = plan_store.insert(
        plan_name="Phase5 批量执行演示",
        plan_type="冒烟测试",
        case_ids=[tc1, tc2],
        trigger_type="手动",
        created_by="seed_phase5_demo",
    )
    print(f"  测试计划: {plan_id}")
    plan_store.close_connection()

    # ── Step 3: Show status before execution ─────────────
    print("\n[3/7] 平台状态...")
    case_store = CaseStore(db_path)
    defect_store = DefectStore(db_path)
    pokb = PageObjectKB()
    pokb_health = pokb.get_health_summary()
    print(f"  用例总数: {case_store.count()}")
    print(f"  POKB 活跃: {pokb_health['active_entries']}")
    print(f"  未关闭缺陷: {defect_store.count_open()}")
    case_store.close()
    defect_store.close()
    pokb.close()

    # ── Step 4: Concurrent execution demo ────────────────
    print("\n[4/7] 并发执行测试计划...")
    try:
        from src.engines.execution_scheduler import ExecutionScheduler

        scheduler = ExecutionScheduler(max_workers=2, headless=True, db_path=db_path)
        summary = scheduler.run_plan(plan_id)
        print(f"  执行结果: {summary.passed}通过 / {summary.failed}失败 / {summary.skipped}跳过")
        print(f"  通过率: {summary.pass_rate}%")
        print(f"  耗时: {summary.duration_ms}ms")
        scheduler.close()
    except Exception as e:
        print(f"  提示: 并发执行需要浏览器环境 ({e})")
        print(f"  跳过实际执行，继续演示后续流程...")

    # ── Step 5: Diagnostic demo ──────────────────────────
    print("\n[5/7] AI 诊断演示...")
    try:
        from src.agents.diagnostic import DiagnosticAgent

        exec_store = ExecutionStore(db_path)
        recent = exec_store.list_recent(limit=1)
        exec_store.close()

        if recent:
            exec_id = recent[0].get("exec_id", "")
            agent = DiagnosticAgent()
            diagnosis = agent.diagnose(exec_id)
            print(f"  执行ID: {exec_id}")
            print(f"  是否为BUG: {diagnosis.is_bug}")
            print(f"  根因: {diagnosis.root_cause}")
            print(f"  置信度: {diagnosis.confidence:.0%}")
            print(f"  建议: {diagnosis.suggestion[:100]}")
        else:
            print("  无执行记录，跳过诊断演示")
    except Exception as e:
        print(f"  诊断跳过: {e}")

    # ── Step 6: Defect loop demo ─────────────────────────
    print("\n[6/7] 缺陷闭环演示...")
    try:
        from src.engines.defect_loop import DefectLoopEngine

        engine = DefectLoopEngine(db_path=db_path)

        # Try to find a failed execution to run diagnosis on
        exec_store = ExecutionStore(db_path)
        recent = exec_store.list_recent(limit=10)
        exec_store.close()

        failed = [r for r in recent if r.get("exec_result") in ("失败", "错误")]
        if failed:
            rec = failed[0]
            result = engine.handle_failure(
                case_id=rec.get("case_id", ""),
                exec_id=rec.get("exec_id", ""),
                fail_reason=rec.get("fail_reason", "Unknown"),
            )
            if result:
                print(f"  自动创建缺陷: {result.get('bug_id')}")
                print(f"  根因: {result.get('root_cause')}")
                print(f"  建议: {result.get('suggestion', '')[:100]}")
            else:
                print("  诊断判定非产品缺陷，未创建缺陷")
        else:
            print("  无失败执行记录，跳过缺陷闭环演示")
    except Exception as e:
        print(f"  缺陷闭环演示跳过: {e}")

    # ── Step 7: Integration status ───────────────────────
    print("\n[7/7] 外部集成状态...")
    from src.integrations.feishu_client import FeishuNotifier
    from src.integrations.tapd_client import TapdClient

    feishu = FeishuNotifier()
    tapd = TapdClient()

    print(f"  飞书 Webhook: {'已配置' if feishu.is_configured else '未配置 (no-op)'}")
    print(f"  TAPD: {'已配置' if tapd.is_configured else '未配置 (no-op)'}")

    # ── Summary ──────────────────────────────────────────
    print(f"\n{'='*60}")
    print(f"  Phase 5 演示完成!")
    print(f"  测试计划: {plan_id}")
    print(f"  提示: 配置 FEISHU_WEBHOOK_URL + TAPD_* 以启用完整闭环")
    print(f"{'='*60}\n")


if __name__ == "__main__":
    seed_demo()
