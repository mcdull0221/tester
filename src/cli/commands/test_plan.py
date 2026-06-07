"""Test plan management commands: create, list, run."""

import sys
from datetime import datetime, timezone
from uuid import uuid4

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.storage.case_store import CaseStore
from src.drivers.pokb import PageObjectKB
from src.drivers.web_driver import WebTestRunner
from src.drivers.data_preparer import DataPreparer
from src.drivers.data_cleaner import DataCleaner
from src.storage.execution_store import ExecutionStore
from src.storage.defect_store import DefectStore
from src.cli.util import generate_session_id, resolve_db_path, print_execution_summary
from src.ui.util import create_defect_for_failure


def cmd_test_plan_create(args):
    """Create a new test plan."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    from src.storage.plan_store import PlanStore

    case_ids = []
    if args.cases:
        case_ids = [c.strip() for c in args.cases.split(',') if c.strip()]

    if args.module:
        case_store = CaseStore(db_path)
        module_cases = case_store.get_by_module(args.module)
        module_ids = [c.case_id for c in module_cases]
        case_ids = list(set(case_ids + module_ids))
        case_store.close()

    store = PlanStore(db_path)
    try:
        plan_id = store.insert(
            plan_name=args.name,
            plan_type=args.plan_type or "自定义",
            case_ids=case_ids,
            trigger_type=args.trigger or "手动",
            created_by=args.created_by or "cli",
        )
        print(f"\n测试计划已创建: {plan_id}")
        print(f"  名称: {args.name}")
        print(f"  类型: {args.plan_type or '自定义'}")
        print(f"  包含用例: {len(case_ids)} 条")
    except ValueError as e:
        print(f"错误: {e}")
        sys.exit(2)
    finally:
        store.close_connection()


def cmd_test_plan_list(args):
    """List test plans."""
    config = load_config()
    setup_logger(level='WARNING')
    db_path = resolve_db_path(args, config)

    from src.storage.plan_store import PlanStore

    store = PlanStore(db_path)
    plans = store.list_all(status=args.status, plan_type=args.plan_type, limit=args.limit or 50)

    if not plans:
        print("无测试计划")
        store.close_connection()
        return

    print(f"\n{'计划编号':<22} {'状态':<8} {'类型':<10} {'名称':<24} {'用例数':<8} {'通过/失败/跳过'}")
    print("-" * 100)
    for p in plans:
        stats = f"{p['passed_cases']}/{p['failed_cases']}/{p['skipped_cases']}"
        print(f"{p['plan_id']:<22} {p['status']:<8} {p['plan_type']:<10} "
              f"{p['plan_name'][:22]:<24} {p['total_cases']:<8} {stats}")

    summary = store.get_summary()
    print(f"\n共 {summary['total_plans']} 个计划 "
          f"(待执行:{summary['pending']} 执行中:{summary['running']} "
          f"已完成:{summary['completed']} 已关闭:{summary['closed']})")

    store.close_connection()


def cmd_test_plan_run(args):
    """Execute all cases in a test plan using the concurrent scheduler."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    if getattr(args, 'sequential', False):
        _test_plan_run_sequential(args, config, db_path)
        return

    workers = getattr(args, 'workers', 2)
    headless = not getattr(args, 'headed', False)

    from src.engines.execution_scheduler import ExecutionScheduler

    def on_done(case_id, result, duration):
        icon = '+' if result == '通过' else '-'
        print(f"  {icon} {case_id}: {result} ({duration}ms)")

    print(f"\n启动并发执行: {workers} workers\n")

    failed_count = 0
    scheduler = ExecutionScheduler(
        max_workers=workers, headless=headless,
        on_case_done=on_done, db_path=db_path,
        browser_type=getattr(args, 'browser', 'chromium'),
    )
    try:
        summary = scheduler.run_plan(args.plan_id)
        failed_count = summary.failed
        print_execution_summary(
            passed=summary.passed, failed=summary.failed,
            skipped=summary.skipped, session_id=summary.session_id,
            duration_ms=summary.duration_ms,
        )
        print(f"  计划: {summary.plan_name}")
        print(f"{'='*50}")
    finally:
        scheduler.close()

    sys.exit(0 if failed_count == 0 else 1)


def _test_plan_run_sequential(args, config, db_path):
    """Fallback: execute plan cases sequentially (for debugging)."""
    from src.storage.plan_store import PlanStore

    store = PlanStore(db_path)
    plan = store.get(args.plan_id)
    if not plan:
        print(f"错误: 测试计划 {args.plan_id} 不存在")
        store.close_connection()
        sys.exit(2)

    case_ids = plan["case_ids"]
    if not case_ids:
        print(f"计划 '{plan['plan_name']}' 没有包含任何用例")
        store.close_connection()
        sys.exit(0)

    print(f"\n执行计划: {plan['plan_name']} ({len(case_ids)} 条用例) [串行模式]\n")

    try:
        store.update_status(args.plan_id, "执行中")
    except ValueError:
        pass

    case_store = CaseStore(db_path)
    pokb = PageObjectKB()
    exec_store = ExecutionStore(db_path)
    defect_store = DefectStore(db_path)
    sess_id = generate_session_id("PLAN")
    exec_env = "Chromium-headless/1920x1080"
    runner = WebTestRunner(pokb, headless=True, viewport_width=1920, viewport_height=1080, screenshot_dir="data/screenshots")
    preparer = DataPreparer()
    cleaner = DataCleaner()

    passed = 0
    failed = 0
    skipped = 0

    for i, case_id in enumerate(case_ids, 1):
        case = case_store.get(case_id)
        if not case:
            print(f"[{i}/{len(case_ids)}] {case_id}: 跳过 (用例不存在)")
            skipped += 1
            continue

        print(f"[{i}/{len(case_ids)}] {case.case_id}: {case.test_item[:60]}")
        data_ctx = preparer.prepare(case)
        result = runner.execute_case(case)
        exec_id = exec_store.insert_from_result(result, exec_env=exec_env, exec_by='cli', session_id=sess_id)
        is_pass = result.result == '通过'
        case_store.update_execution_stats(case.case_id, datetime.now(timezone.utc).isoformat(), exec_env, is_pass)

        if result.result in ('失败', '错误'):
            bug_id = create_defect_for_failure(defect_store, case, exec_id, result, prefix="[测试计划]")
            exec_store.link_bug(exec_id, bug_id)
            failed += 1
        else:
            passed += 1
        cleaner.cleanup(data_ctx)
        icon = '+' if is_pass else '-'
        print(f"  {icon} {result.result} ({result.duration_ms}ms)")

    store.update_stats(args.plan_id, total=len(case_ids), passed=passed, failed=failed, skipped=skipped)
    try:
        store.update_status(args.plan_id, "已完成")
    except ValueError:
        pass

    print_execution_summary(passed=passed, failed=failed, skipped=skipped)

    case_store.close()
    pokb.close()
    exec_store.close()
    defect_store.close()
    store.close_connection()
    sys.exit(0 if failed == 0 else 1)
