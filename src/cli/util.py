"""Shared CLI utilities — session ID generation, table printing, summaries.

Extracts duplicated logic from cmd_execute, _cmd_test_plan_run_sequential, etc.
"""

from datetime import datetime, timezone
from uuid import uuid4


def generate_session_id(prefix: str = "SESSION") -> str:
    """Generate a unique session ID with date prefix."""
    return f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{uuid4().hex[:6]}"


def resolve_db_path(args, config: dict) -> str:
    """Resolve database path from args or config."""
    return args.db or config.get("storage", {}).get("sqlite_path", "data/platform.db")


def print_table(headers: list[str], rows: list[list[str]], title: str | None = None) -> None:
    """Print a formatted table with aligned columns.

    Args:
        headers: Column headers.
        rows: List of rows, each row is a list of string values.
        title: Optional title printed before the table.
    """
    if title:
        print(f"\n{title}")

    # Calculate column widths
    col_widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            if i < len(col_widths):
                col_widths[i] = max(col_widths[i], len(str(cell)))

    # Header
    header_line = "  ".join(f"{h:<{w}}" for h, w in zip(headers, col_widths))
    print(header_line)
    print("-" * len(header_line))

    # Rows
    for row in rows:
        padded = []
        for i, cell in enumerate(row):
            if i < len(col_widths):
                padded.append(f"{str(cell):<{col_widths[i]}}")
            else:
                padded.append(str(cell))
        print("  ".join(padded))


def print_execution_summary(passed: int, failed: int, skipped: int = 0,
                            total: int | None = None, session_id: str | None = None,
                            duration_ms: int | None = None) -> None:
    """Print a standardized execution summary block."""
    total = total or (passed + failed + skipped)
    pct = (passed / total * 100) if total > 0 else 0.0
    width = 50
    print(f"\n{'='*width}")
    print(f"  执行完成: {passed} 通过, {failed} 失败, {skipped} 跳过 (共 {total} 条)")
    print(f"  通过率: {pct:.1f}%")
    if session_id:
        print(f"  会话ID: {session_id}")
    if duration_ms is not None:
        print(f"  耗时: {duration_ms}ms")
    print(f"{'='*width}")
