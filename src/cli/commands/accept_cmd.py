"""Acceptance verification command — re-run associated cases for a defect."""

import sys

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.cli.util import resolve_db_path


def cmd_accept(args):
    """Run acceptance verification on a defect (re-run associated cases)."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    from src.agents.acceptance import AcceptanceAgent

    headless = not getattr(args, 'headed', False)
    agent = AcceptanceAgent(db_path=db_path, headless=headless)

    if args.bug_id:
        print(f"\n正在验收缺陷 {args.bug_id}...")
        result = agent.accept(args.bug_id)
        _print_acceptance_result(args.bug_id, result)
    elif args.plan_id:
        _accept_plan_defects(args.plan_id, agent, db_path)
    else:
        print("请指定 --bug-id 或 --plan-id")
        sys.exit(2)


def _print_acceptance_result(bug_id, result):
    """Print a single acceptance result."""
    print(f"\n验收结果: {bug_id}")
    print(f"{'='*50}")
    print(f"  验收通过: {'是' if result.accepted else '否'}")
    print(f"  执行动作: {result.action_taken}")
    print(f"  备注: {result.note}")
    print(f"  重跑用例: {len(result.rerun_results)} 条")
    for case_id, passed, dur in result.rerun_results:
        icon = '[PASS]' if passed else '[FAIL]'
        print(f"    {icon} {case_id} ({dur}ms)")
    print(f"{'='*50}")


def _accept_plan_defects(plan_id, agent, db_path):
    """Accept all resolved defects in a plan."""
    from src.storage.plan_store import PlanStore
    from src.storage.defect_store import DefectStore

    plan_store = PlanStore(db_path)
    plan = plan_store.get(plan_id)
    plan_store.close_connection()

    if not plan:
        print(f"错误: 测试计划 {plan_id} 不存在")
        sys.exit(2)

    defect_store = DefectStore(db_path)
    open_defects = defect_store.list_open()
    plan_case_ids = set(plan.get("case_ids", []))
    plan_defects = [
        d for d in open_defects
        if d.get("status") == "已修复" and d.get("case_id") in plan_case_ids
    ]
    defect_store.close()

    if not plan_defects:
        print(f"计划 {plan_id} 中无待验收的缺陷")
        return

    print(f"\n验收计划 {plan_id} 中 {len(plan_defects)} 条已修复缺陷...\n")
    for d in plan_defects:
        bug_id = d.get("bug_id", "")
        result = agent.accept(bug_id)
        icon = '✅' if result.accepted else '❌'
        print(f"  {icon} {bug_id}: {result.action_taken}")
