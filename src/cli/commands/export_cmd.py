"""Export test cases to Excel."""

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.storage.case_store import CaseStore
from src.cli.util import resolve_db_path


def cmd_export(args):
    """Export test cases to Excel."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    store = CaseStore(db_path)
    count = store.export_to_excel(args.output or 'data/cases/测试用例库.xlsx')
    store.close()

    print(f"\n导出完成: {count} 条用例 → {args.output or 'data/cases/测试用例库.xlsx'}")
