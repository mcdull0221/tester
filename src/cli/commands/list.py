"""List test cases."""

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.storage.case_store import CaseStore
from src.cli.util import resolve_db_path, print_table


def cmd_list(args):
    """List test cases."""
    config = load_config()
    setup_logger(level='WARNING')
    db_path = resolve_db_path(args, config)

    store = CaseStore(db_path)
    cases = store.list_all(
        status=args.status,
        priority=args.priority,
        module_path=args.module,
        review_status=args.review,
        limit=args.limit or 100,
    )

    if not cases:
        print("无用例匹配条件")
        store.close()
        return

    headers = ["用例编号", "P", "状态", "子功能", "测试项", "最后执行", "执行/通过/失败"]
    rows = []
    for c in cases:
        last = (c.last_exec_at or '')[:10] if c.last_exec_at else '-'
        stats = f"{c.exec_count}/{c.pass_count}/{c.fail_count}"
        rows.append([
            c.case_id, c.priority, c.status,
            c.sub_function[:16], c.test_item[:28],
            last, stats,
        ])

    print_table(headers, rows)
    print(f"\n共 {len(cases)} 条用例")
    store.close()
