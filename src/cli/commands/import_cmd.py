"""Import test cases from external files."""

import sys

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.cli.util import resolve_db_path


def cmd_import(args):
    """Import test cases from Excel or XMind files."""
    config = load_config()
    setup_logger(level='INFO')
    db_path = resolve_db_path(args, config)

    if args.type == 'excel':
        from scripts.import_excel_cases import import_excel
        count = import_excel(
            args.input, sheet_name=args.sheet,
            module_path=args.module or '',
            mapping_file=args.mapping, db_path=db_path,
        )
    elif args.type == 'xmind':
        from scripts.import_xmind_cases import import_xmind
        count = import_xmind(
            args.input, module_path=args.module or '',
            structure_str=args.structure, db_path=db_path,
        )
    else:
        print(f"不支持的导入类型: {args.type} (支持: excel, xmind)")
        sys.exit(2)

    print(f"\n导入完成: {count} 条用例")
