"""POKB CLI — vision crawl, refresh, and management commands."""

import sys

from src.utils.config import load_config, get_midscene_config
from src.utils.logger import setup_logger
from src.cli.util import resolve_db_path


def cmd_pokb_crawl(args):
    """Crawl a single page and register elements in POKB."""
    config = load_config()
    setup_logger(level='INFO')
    mc = get_midscene_config()

    crawler = _build_crawler(mc, args)

    url = args.url
    name = getattr(args, 'name', '') or ''
    print(f"\n👁️ 视觉爬取: {url}")
    po_ids = crawler.crawl_page(url, name)

    if po_ids:
        print(f"\n✅ 注册 {len(po_ids)} 个页面对象到 POKB:")
        for pid in po_ids[:20]:
            print(f"  • {pid}")
        if len(po_ids) > 20:
            print(f"  ... 还有 {len(po_ids) - 20} 个")
    else:
        print("\n⚠️ 未发现任何可交互元素")
        sys.exit(1)


def cmd_pokb_crawl_flow(args):
    """Crawl a multi-page flow and register elements in POKB."""
    config = load_config()
    setup_logger(level='INFO')
    mc = get_midscene_config()

    crawler = _build_crawler(mc, args)

    steps = getattr(args, 'steps', '') or ''
    if isinstance(steps, str):
        steps = [s.strip() for s in steps.split(',') if s.strip()]

    print(f"\n👁️ 流程爬取: {args.start_url} ({len(steps)} 步)")
    results = crawler.crawl_flow(args.start_url, steps)

    total = sum(len(ids) for ids in results.values())
    print(f"\n✅ 完成: {len(results)} 个页面, 共 {total} 个元素")
    for url, po_ids in results.items():
        print(f"  {url}: {len(po_ids)} 个")


def cmd_pokb_refresh(args):
    """Refresh stale POKB entries by re-crawling their pages."""
    config = load_config()
    setup_logger(level='INFO')
    mc = get_midscene_config()

    crawler = _build_crawler(mc, args)
    days = getattr(args, 'days', 7)

    print(f"\n🔄 刷新过期 POKB 条目 ({days} 天未验证)")
    refreshed = crawler.refresh_expired(days=days)
    print(f"✅ 刷新 {refreshed} 条")


def _build_crawler(mc: dict, args) -> "VisionCrawler":
    """Build a VisionCrawler instance from args and config."""
    from src.drivers.pokb_vision_crawler import VisionCrawler

    config = load_config()
    headless = not getattr(args, 'headed', False)
    db_path = resolve_db_path(args, config)

    return VisionCrawler(
        midscene_config=mc,
        headless=headless,
        browser_type=getattr(args, 'browser', 'chromium'),
        pokb_path=db_path.replace('platform.db', 'pokb.db') if db_path else 'data/pokb.db',
    )
