"""Analytics CLI command — trend data and summary statistics."""

import json
import sys

from src.utils.config import load_config
from src.utils.logger import setup_logger
from src.cli.util import resolve_db_path


def cmd_analytics(args):
    """Show trend analytics: daily pass rates, defect rates, module distribution."""
    config = load_config()
    setup_logger(level="WARNING")
    db_path = resolve_db_path(args, config)

    from src.analytics.trend_analyzer import TrendAnalyzer

    days = getattr(args, "days", 30)
    output_format = getattr(args, "format", "table")

    analyzer = TrendAnalyzer(db_path)
    trend_data = analyzer.summary(days=days)

    if output_format == "json":
        print(json.dumps(trend_data, ensure_ascii=False, indent=2, default=str))
        return

    # ── Table format ──
    print(f"\n[Trend] 趋势分析报告 (近 {days} 天)")
    print(f"{'='*60}")
    print(f"Total executions: {trend_data['total_executions']}")
    print(f"Avg pass rate: {trend_data['avg_pass_rate']}%")
    print(f"New defects: {trend_data['total_defects']}")
    print()

    # Daily pass rate
    pass_data = trend_data["pass_rate_trend"]
    active_days = [d for d in pass_data if d["total"] > 0]
    if active_days:
        print("[PassRate] 每日通过率趋势 (活跃日):")
        print(f"  {'日期':<12} {'总计':<6} {'通过':<6} {'失败':<6} {'通过率'}")
        for d in active_days:
            print(f"  {d['date']:<12} {d['total']:<6} {d['passed']:<6} "
                  f"{d['failed']:<6} {d['pass_rate']}%")
    else:
        print("[PassRate] 每日通过率趋势: 无数据")

    # Module failures
    print(f"\n[Module] 按模块故障分布:")
    module_data = trend_data["module_failures"]
    if module_data:
        print(f"  {'模块':<30} {'失败':<6} {'总计':<6} {'失败率'}")
        for m in module_data:
            print(f"  {m['module'][:28]:<30} {m['failures']:<6} {m['total']:<6} {m['fail_rate']}%")
    else:
        print("  无数据")

    # Plan stats
    plan_data = trend_data["plan_stats"]
    if plan_data:
        print(f"\n[Plans] 近期计划统计:")
        for p in plan_data:
            icon = "+" if p["pass_rate"] >= 80 else "-"
            print(f"  {icon} {p['plan_name'][:24]:<26} {p['pass_rate']}% "
                  f"({p['passed']}/{p['total']}) [{p['status']}]")
    print()
