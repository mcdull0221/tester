"""Report generation CLI command — generate HTML/PDF test reports."""

import sys

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.cli.util import resolve_db_path


def cmd_report(args):
    """Generate test execution report for a plan or defect summary."""
    config = load_config()
    setup_logger(level="INFO")
    db_path = resolve_db_path(args, config)

    format = getattr(args, "format", "html")
    days = getattr(args, "days", 7)

    if getattr(args, "plan_id", None):
        _generate_plan_report(args.plan_id, format, args, db_path)
    elif getattr(args, "defects", False):
        _generate_defect_report(days, db_path)
    else:
        print("请指定 --plan-id 或 --defects")
        sys.exit(2)


def _generate_plan_report(plan_id: str, format: str, args, db_path: str) -> None:
    """Generate a test plan execution report."""
    from src.reports.report_generator import ReportGenerator

    gen = ReportGenerator(db_path)
    try:
        output = getattr(args, "output", None)
        if format == "pdf":
            result_path = gen.generate_plan_report(plan_id, format="pdf")
            print(f"\nPDF 报告已生成: {result_path}")
        else:
            html = gen.generate_plan_report(plan_id, format="html")
            if output:
                saved = gen.save_report(html, output)
                print(f"\nHTML 报告已生成: {saved}")
            else:
                # Print to stdout when no output file specified
                print(html)
    except ValueError as e:
        print(f"错误: {e}")
        sys.exit(2)


def _generate_defect_report(days: int, db_path: str) -> None:
    """Generate a defect summary report."""
    from src.reports.report_generator import ReportGenerator

    gen = ReportGenerator(db_path)
    output_path = f"data/reports/defect_report_{days}d.html"

    try:
        html = gen.generate_defect_report(days=days)
        saved = gen.save_report(html, output_path)
        print(f"\n缺陷报告已生成: {saved}")
        print(f"统计周期: 近 {days} 天")
    except Exception as e:
        print(f"错误: {e}")
        sys.exit(2)
