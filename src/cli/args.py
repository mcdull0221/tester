"""Shared argparse argument factories.

Eliminates duplicate --db, --headed, --workers, --module definitions
that were repeated 13+ times in the original run.py.
"""

import argparse


def add_db_arg(parser: argparse.ArgumentParser) -> None:
    """Add --db argument to a (sub)parser."""
    parser.add_argument("--db", help="数据库路径")


def add_headless_arg(parser: argparse.ArgumentParser, default: bool = True) -> None:
    """Add --headed flag (negates headless)."""
    parser.add_argument("--headed", action="store_true", help="有头模式 (显示浏览器)")


def add_workers_arg(parser: argparse.ArgumentParser, default: int = 2) -> None:
    """Add --workers/-w argument for concurrency."""
    parser.add_argument(
        "--workers", "-w", type=int, default=default,
        help=f"并发 worker 数 (默认{default})",
    )


def add_module_arg(parser: argparse.ArgumentParser) -> None:
    """Add --module/-m argument for module filtering."""
    parser.add_argument("--module", "-m", help="模块路径过滤")


def add_priority_arg(parser: argparse.ArgumentParser) -> None:
    """Add --priority/-p argument for priority filtering."""
    parser.add_argument("--priority", "-p", help="优先级过滤 (P0/P1/P2/P3)")


def add_limit_arg(parser: argparse.ArgumentParser, default: int | None = None) -> None:
    """Add --limit/-n argument for max results."""
    parser.add_argument("--limit", "-n", type=int, help=f"最大返回数{'' if default is None else f' (默认 {default})'}")


def add_embedding_arg(parser: argparse.ArgumentParser, default: str = "stub") -> None:
    """Add --embedding argument for embedding provider selection."""
    parser.add_argument(
        "--embedding", choices=["openai", "local", "stub"], default=default,
        help=f"嵌入提供者 (默认: {default})",
    )


def add_browser_arg(parser: argparse.ArgumentParser, default: str = "chromium") -> None:
    """Add --browser argument for browser type selection."""
    parser.add_argument(
        "--browser", choices=["chromium", "firefox", "webkit", "edge"],
        default=default, help=f"浏览器类型 (默认: {default})",
    )
