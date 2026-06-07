"""TAPD sync command."""

import sys

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.cli.util import resolve_db_path


def cmd_tapd_sync(args):
    """Push/pull defects to/from TAPD."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    from src.integrations.tapd_sync import TapdSyncService

    service = TapdSyncService(db_path=db_path)

    if args.pull:
        print("正在从 TAPD 拉取缺陷更新...")
        count = service.pull_from_tapd(status=args.status or "")
        print(f"拉取完成: {count} 条缺陷已更新")
    elif args.bug_id:
        print(f"正在推送缺陷 {args.bug_id} 到 TAPD...")
        tapd_id = service.push_to_tapd(args.bug_id)
        if tapd_id:
            print(f"推送成功: TAPD ID = {tapd_id}")
        else:
            print("推送失败 (检查 TAPD 配置或缺陷状态)")
    elif args.all:
        print("正在推送所有未同步的缺陷到 TAPD...")
        count = service.push_all_open()
        print(f"推送完成: {count} 条缺陷已同步")
    else:
        print("请指定 --push/--pull/--bug-id/--all")
        service.close()
        sys.exit(2)

    service.close()
