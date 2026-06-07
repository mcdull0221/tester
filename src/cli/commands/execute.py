"""Execute test cases — single or by module."""

import sys
from datetime import datetime, timezone

from loguru import logger

from src.utils.config import load_config, get_midscene_config
from src.utils.logger import setup_logger
from src.drivers.pokb import PageObjectKB
from src.drivers.web_driver import WebTestRunner
from src.drivers.midscene_runner import MidsceneRunner
from src.drivers.hybrid_runner import HybridRunner
from src.drivers.data_preparer import DataPreparer
from src.drivers.data_cleaner import DataCleaner
from src.storage.case_store import CaseStore
from src.storage.execution_store import ExecutionStore
from src.storage.defect_store import DefectStore
from src.cli.util import generate_session_id, resolve_db_path, print_execution_summary
from src.ui.util import create_defect_for_failure


def cmd_execute(args):
    """Execute one or more test cases."""
    config = load_config()
    setup_logger(level=config.get('logging', {}).get('level', 'INFO'))

    headless = not getattr(args, 'headed', False)
    db_path = resolve_db_path(args, config)
    runner_type = getattr(args, 'runner', 'pokb')

    case_store = CaseStore(db_path)
    pokb = PageObjectKB()
    exec_store = ExecutionStore(db_path)
    defect_store = DefectStore(db_path)

    # Collect cases
    if args.case_id:
        case = case_store.get(args.case_id)
        if not case:
            print(f"错误: 用例 {args.case_id} 不存在")
            sys.exit(2)
        cases = [case]
    elif args.module:
        cases = case_store.get_by_module(args.module)
        if not cases:
            print(f"错误: 模块 '{args.module}' 下无用例")
            sys.exit(2)
    else:
        print("错误: 请指定 --case-id 或 --module")
        sys.exit(2)

    if getattr(args, 'priority', None):
        cases = [c for c in cases if c.priority == args.priority]

    if not cases:
        print("无符合条件的用例")
        sys.exit(0)

    print(f"\n准备执行 {len(cases)} 条用例...\n")

    sess_id = generate_session_id("SESSION")
    browser_type = getattr(args, 'browser', 'chromium')
    exec_env = f"{browser_type.capitalize()}-{'headless' if headless else 'headed'}/1920x1080"

    if runner_type == "midscene":
        mc = get_midscene_config()
        runner = MidsceneRunner(
            pokb, headless=headless, viewport_width=1920, viewport_height=1080,
            screenshot_dir="data/screenshots",
            browser_type=browser_type,
            base_url=get_target_url(),
            midscene_config=mc,
            use_midscene_js=mc.get('enabled', False),
        )
    elif runner_type == "auto":
        mc = get_midscene_config()
        runner = HybridRunner(
            pokb, headless=headless, viewport_width=1920, viewport_height=1080,
            screenshot_dir="data/screenshots",
            browser_type=browser_type,
            base_url=get_target_url(),
            midscene_config=mc,
        )
    else:
        runner = WebTestRunner(
            pokb, headless=headless, viewport_width=1920, viewport_height=1080,
            screenshot_dir="data/screenshots",
            browser_type=browser_type,
            base_url=get_target_url(),
        )
    preparer = DataPreparer()
    cleaner = DataCleaner()

    passed = 0
    failed = 0

    for i, case in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {case.case_id}: {case.test_item[:60]}")
        data_ctx = preparer.prepare(case)
        result = runner.execute_case(case)
        exec_id = exec_store.insert_from_result(result, exec_env=exec_env, exec_by='cli', session_id=sess_id)
        is_pass = result.result == '通过'
        case_store.update_execution_stats(case.case_id, datetime.now(timezone.utc).isoformat(), exec_env, is_pass)
        case_store.update_actual_result(case.case_id, result.actual_result, is_pass)

        if result.result in ('失败', '错误'):
            bug_id = create_defect_for_failure(defect_store, case, exec_id, result)
            exec_store.link_bug(exec_id, bug_id)
            failed += 1
        else:
            passed += 1

        cleaner.cleanup(data_ctx)

        icon = '+' if is_pass else '-'
        print(f"  {icon} {result.result} ({result.duration_ms}ms, {len(result.step_results)}步, 自愈{result.self_heal_events}次)")
        if result.fail_reason:
            print(f"     原因: {result.fail_reason[:200]}")

    print_execution_summary(passed=passed, failed=failed, total=len(cases), session_id=sess_id)

    pokb.close()
    case_store.close()
    exec_store.close()
    defect_store.close()

    sys.exit(0 if failed == 0 else 1)
