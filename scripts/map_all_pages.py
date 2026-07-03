#!/usr/bin/env python
"""
Site mapper using pre-crawled page list.
Visits each page, takes screenshot, counts elements, builds knowledge graph.
"""
import os, sys, json, time, base64
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from dotenv import load_dotenv
load_dotenv(override=True)

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from playwright.sync_api import sync_playwright
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from scripts.explore_utils import close_any_dialog

OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")

# Load pre-crawled page list
PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"


def ss(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=False)
    return path


def run():
    print("=" * 70)
    print("  TianXuan Site Mapper (from pre-crawled list)")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Load pages
    pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    print(f"  Loaded {len(pages)} pages from {PAGES_FILE.name}")

    # Group by module
    modules = {}
    for p in pages:
        mod = p.get("module", "unknown")
        if mod not in modules:
            modules[mod] = []
        modules[mod].append(p)

    print(f"  Modules: {', '.join(f'{m}({len(ps)})' for m, ps in sorted(modules.items()))}")

    # Initialize knowledge graph store
    store = KnowledgeGraphStore(db_path=str(PROJECT_ROOT / "data" / "site_map.db"))

    # Start browser
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try:
            ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except:
            pass
    context = browser.new_context(**ctx_kw)
    page = context.new_page()

    # Navigate to first page to check login
    first_url = pages[0]["url"]
    page.goto(first_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    if "/auth/login" in page.url or "/auth/qrcode-login" in page.url:
        print("\n  Need login. Opening login page...")
        page.goto("https://app.example.com/#/auth/login", wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("  >>> Please LOGIN in browser (180s) <<<")
        t0 = time.time()
        while time.time() - t0 < 180:
            if "/auth/login" not in page.url and "/auth/qrcode-login" not in page.url:
                print("  >>> Login detected!")
                try:
                    ss_state = context.storage_state()
                    auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding="utf-8")
                except:
                    pass
                break
            time.sleep(2)
        else:
            print("  >>> Login timeout!")
            browser.close()
            pw.stop()
            store.close()
            return

    print(f"\n  Logged in: {page.title()}")

    # ================================================================
    # Visit each page and record data
    # ================================================================
    print("\n" + "=" * 70)
    print("  VISITING PAGES")
    print("=" * 70)

    results = []
    for i, p in enumerate(pages, 1):
        url = p["url"]
        title = p["title"]
        module = p.get("module", "unknown")

        print(f"\n  [{i}/{len(pages)}] {title} ({module})")

        try:
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2500)
            close_any_dialog(page, timeout=500)

            # Check if redirected to login
            if "/auth/login" in page.url or "/auth/qrcode-login" in page.url:
                print(f"    -> Redirected to login (auth expired)")
                results.append({"url": url, "title": title, "module": module, "status": "auth_required"})
                # Try navigating back
                page.goto(url, wait_until="load", timeout=15000)
                page.wait_for_timeout(2000)
                if "/auth/login" in page.url:
                    print("    -> Auth truly expired, stopping.")
                    break

            # Screenshot
            ss(page, f"{i:03d}_{title[:20]}")

            # Count elements
            stats = page.evaluate("""() => {
                const buttons = document.querySelectorAll('button, [role="button"]');
                const inputs = document.querySelectorAll('input, select, textarea');
                const tables = document.querySelectorAll('table, [class*="table"]');
                const links = document.querySelectorAll('a[href]');
                const menus = document.querySelectorAll('[class*="menu-item"]');
                return {
                    buttons: buttons.length,
                    inputs: inputs.length,
                    tables: tables.length,
                    links: links.length,
                    menus: menus.length,
                    total: buttons.length + inputs.length + tables.length,
                };
            }""")

            # Get page title from browser
            page_title = page.title()

            # Store in knowledge graph
            store.add_page_node(
                url=url,
                title=page_title or title,
                page_type="unknown",
                element_count=stats["total"],
                depth_score=min(stats["total"] / 20, 1.0),
            )

            # Add navigation edges from sidebar
            parent_url = f"https://app.example.com/#/{module}"
            store.add_navigation_edge(parent_url, url, f"sidebar:{title}")

            result = {
                "url": url, "title": title, "module": module,
                "page_title": page_title, "status": "ok",
                "buttons": stats["buttons"], "inputs": stats["inputs"],
                "tables": stats["tables"], "total": stats["total"],
            }
            results.append(result)

            print(f"    -> OK | buttons={stats['buttons']} inputs={stats['inputs']} tables={stats['tables']}")

        except Exception as e:
            print(f"    -> ERROR: {str(e)[:80]}")
            results.append({"url": url, "title": title, "module": module, "status": "error", "error": str(e)[:80]})

    # ================================================================
    # Summary
    # ================================================================
    print("\n" + "=" * 70)
    print("  SITE MAP SUMMARY")
    print("=" * 70)

    ok_count = sum(1 for r in results if r.get("status") == "ok")
    auth_count = sum(1 for r in results if r.get("status") == "auth_required")
    err_count = sum(1 for r in results if r.get("status") == "error")

    print(f"\n  Total: {len(results)} | OK: {ok_count} | Auth Required: {auth_count} | Error: {err_count}")

    # Module summary
    print(f"\n  By Module:")
    for mod in sorted(modules.keys()):
        mod_results = [r for r in results if r.get("module") == mod]
        mod_ok = sum(1 for r in mod_results if r.get("status") == "ok")
        print(f"    {mod}: {mod_ok}/{len(mod_results)} pages accessible")

    # Pages with most elements
    accessible = [r for r in results if r.get("status") == "ok"]
    if accessible:
        accessible.sort(key=lambda x: x.get("total", 0), reverse=True)
        print(f"\n  Top 10 most complex pages:")
        for r in accessible[:10]:
            print(f"    {r['total']:>3} elements | {r['title'][:25]:<25} | {r['module']}")

    # Save report
    report = {
        "timestamp": datetime.now().isoformat(),
        "total_pages": len(results),
        "ok": ok_count, "auth_required": auth_count, "error": err_count,
        "results": results,
    }
    report_path = OUTPUT_DIR / f"{now_str}_site_map_full.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    # Knowledge graph stats
    all_pages = store.list_all_pages()
    print(f"\n  Knowledge graph: {len(all_pages)} pages stored")

    browser.close()
    pw.stop()
    store.close()


if __name__ == "__main__":
    run()
