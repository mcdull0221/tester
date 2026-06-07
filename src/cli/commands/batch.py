"""Batch execute test cases by filter criteria."""

import sys

from src.utils.config import load_config, get_midscene_config
from src.utils.logger import setup_logger
from src.storage.case_store import CaseStore
from src.cli.util import resolve_db_path, print_execution_summary


def cmd_batch_execute(args):
    """Batch execute test cases by filter criteria."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    workers = getattr(args, 'workers', 2)
    headless = not getattr(args, 'headed', False)
    runner_type = getattr(args, 'runner', 'pokb')

    case_store = CaseStore(db_path)
    cases = case_store.list_all(
        status='启用', priority=args.priority,
        module_path=args.module, limit=args.limit or 100,
    )
    case_store.close()

    if not cases:
        print("无符合条件的用例")
        return

    case_ids = [c.case_id for c in cases]
    print(f"\n批量执行 {len(case_ids)} 条用例 (workers={workers})...\n")

    from src.engines.execution_scheduler import ExecutionScheduler

    def on_done(case_id, result, duration):
        icon = '+' if result == '通过' else '-'
        print(f"  {icon} {case_id}: {result} ({duration}ms)")

    failed_count = 0
    kwargs = dict(
        max_workers=workers, headless=headless,
        on_case_done=on_done, db_path=db_path,
        browser_type=getattr(args, 'browser', 'chromium'),
        runner_type=runner_type,
    )
    if runner_type == "midscene":
        kwargs["midscene_config"] = get_midscene_config()
    elif runner_type == "auto":
        kwargs["midscene_config"] = get_midscene_config()

    scheduler = ExecutionScheduler(**kwargs)
    try:
        summary = scheduler.run_cases(case_ids)
        failed_count = summary.failed
        print_execution_summary(
            passed=summary.passed, failed=summary.failed,
            skipped=summary.skipped, duration_ms=summary.duration_ms,
        )
    finally:
        scheduler.close()

    sys.exit(0 if failed_count == 0 else 1)
