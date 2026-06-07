"""Schedule CLI command — manage cron-based test plan execution."""

import sys

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.cli.util import resolve_db_path
from src.engines.cron_scheduler import parse_cron


def cmd_schedule(args):
    """Manage scheduled test plan execution."""
    config = load_config()
    setup_logger(level="INFO")
    db_path = resolve_db_path(args, config)

    action = getattr(args, "schedule_action", "list")

    if action == "set":
        _cmd_schedule_set(args, db_path)
    elif action == "remove":
        _cmd_schedule_remove(args, db_path)
    elif action == "list":
        _cmd_schedule_list(args, db_path)
    elif action == "start":
        _cmd_schedule_start(args, db_path)
    elif action == "stop":
        _cmd_schedule_stop(args, db_path)
    else:
        print(f"未知调度操作: {action}")
        sys.exit(2)


def _cmd_schedule_set(args, db_path: str) -> None:
    """Set a cron schedule for a test plan."""
    cron_expr = getattr(args, "cron", "")
    if not cron_expr:
        print("错误: 请指定 --cron 表达式 (例如 '0 9 * * 1-5')")
        sys.exit(2)

    # Validate cron expression
    fields = cron_expr.strip().split()
    if len(fields) != 5:
        print(f"错误: cron 表达式格式无效 '{cron_expr}' — 需要 5 个字段 (分 时 日 月 周)")
        sys.exit(2)

    from src.storage.plan_store import PlanStore

    store = PlanStore(db_path)
    try:
        plan = store.get(args.plan_id)
        if not plan:
            print(f"错误: 测试计划 {args.plan_id} 不存在")
            sys.exit(2)

        store.update(args.plan_id, cron_expression=cron_expr)
        if plan.get("status") != "待执行":
            store.update_status(args.plan_id, "待执行")

        print(f"\n定时执行已设置:")
        print(f"  计划: {plan.get('plan_name', args.plan_id)} ({args.plan_id})")
        print(f"  Cron: {cron_expr}")
        print(f"  状态: 待执行")
        print(f"\n提示: 使用 'python run.py schedule start' 启动调度器")
    except ValueError as e:
        print(f"错误: {e}")
        sys.exit(2)
    finally:
        store.close_connection()


def _cmd_schedule_remove(args, db_path: str) -> None:
    """Remove cron schedule from a test plan."""
    from src.storage.plan_store import PlanStore

    store = PlanStore(db_path)
    try:
        plan = store.get(args.plan_id)
        if not plan:
            print(f"错误: 测试计划 {args.plan_id} 不存在")
            sys.exit(2)

        store.update(args.plan_id, cron_expression="")
        print(f"已移除定时执行: {plan.get('plan_name', args.plan_id)} ({args.plan_id})")
    finally:
        store.close_connection()


def _cmd_schedule_list(args, db_path: str) -> None:
    """List all test plans with scheduled execution."""
    from src.storage.plan_store import PlanStore

    store = PlanStore(db_path)
    try:
        plans = store.list_all(limit=200)
        scheduled = [p for p in plans if p.get("cron_expression", "")]

        if not scheduled:
            print("无已调度的测试计划")
            return

        print(f"\n{'计划编号':<22} {'名称':<24} {'Cron 表达式':<22} {'状态':<8} {'下次执行'}")
        print("-" * 100)
        for p in scheduled:
            print(
                f"{p['plan_id']:<22} {p['plan_name'][:22]:<24} "
                f"{p.get('cron_expression', ''):<22} {p.get('status', ''):<8} "
                f"{p.get('next_run_at', '-')}"
            )
        print(f"\n共 {len(scheduled)} 个已调度计划")
    finally:
        store.close_connection()


# ── Scheduler daemon management ──────────────────────────────

_scheduler_instance = None


def _cmd_schedule_start(args, db_path: str) -> None:
    """Start the CronScheduler background daemon."""
    global _scheduler_instance

    from src.engines.cron_scheduler import CronScheduler

    if _scheduler_instance and _scheduler_instance.is_running:
        print("调度器已在运行中")
        return

    poll = getattr(args, "interval", 60)
    workers = getattr(args, "workers", 2)
    headless = not getattr(args, "headed", False)

    _scheduler_instance = CronScheduler(
        db_path=db_path,
        poll_interval=poll,
        max_workers=workers,
        headless=headless,
    )
    _scheduler_instance.start()

    print(f"\n调度器已启动 (轮询间隔: {poll}s, workers: {workers})")
    print("按 Ctrl+C 停止调度器")
    print(f"共管理 {_count_scheduled(db_path)} 个定时计划")

    try:
        import time
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n收到中断信号，正在停止调度器...")
        _scheduler_instance.stop()
        print("调度器已停止")


def _cmd_schedule_stop(args, db_path: str) -> None:
    """Stop the CronScheduler daemon (called as standalone command)."""
    global _scheduler_instance

    if _scheduler_instance and _scheduler_instance.is_running:
        _scheduler_instance.stop()
        _scheduler_instance = None
        print("调度器已停止")
    else:
        print("调度器未在运行")


def _count_scheduled(db_path: str) -> int:
    """Count plans with cron expression set."""
    from src.storage.plan_store import PlanStore
    store = PlanStore(db_path)
    try:
        plans = store.list_all(limit=200)
        return sum(1 for p in plans if p.get("cron_expression", ""))
    finally:
        store.close_connection()
