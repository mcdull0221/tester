#!/usr/bin/env python
"""Quick device page scan - screenshots + element count, no VL."""
import os, sys, json, time, math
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
PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"


def do_login(page, context):
    page.goto("https://app.example.com/#/auth/login", wait_until="load", timeout=15000)
    page.wait_for_timeout(3000)
    if '/auth/login' not in page.url:
        return True

    print("  Logging in...")
    page.locator('button:has-text("Super")').click()
    page.wait_for_timeout(1000)
    opts = page.locator('[role="option"]')
    if opts.count() > 0:
        opts.first.click()
        page.wait_for_timeout(500)

    page.locator('input[placeholder*="用户"]').first.fill(os.getenv('TEST_USERNAME', ''))
    page.wait_for_timeout(200)
    page.locator('input[placeholder*="密码"]').fill(os.getenv('TEST_PASSWORD', ''))
    page.wait_for_timeout(200)

    cdp = context.new_cdp_session(page)
    handle = page.locator('[name="captcha-action"]')
    hb = handle.bounding_box()
    track = page.locator('#v-5-form-item')
    tb = track.bounding_box()
    cx = hb['x'] + hb['width'] / 2
    cy = hb['y'] + hb['height'] / 2
    end_x = tb['x'] + tb['width'] - hb['width'] / 2 - 2
    dist = end_x - cx

    cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": cx, "y": cy, "button": "left", "clickCount": 1})
    page.wait_for_timeout(50)
    for i in range(1, 81):
        p = i / 80
        e = (1 - math.cos(p * math.pi)) / 2
        cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": cx + dist * e, "y": cy + math.sin(p * math.pi * 6) * 1.5, "button": "left"})
        page.wait_for_timeout(18)
    page.wait_for_timeout(100)
    cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": end_x, "y": cy, "button": "left", "clickCount": 1})
    page.wait_for_timeout(2000)
    cdp.detach()

    page.locator('button:has-text("登录")').click()
    page.wait_for_timeout(5000)

    if '/auth/login' not in page.url:
        auth_path = PROJECT_ROOT / "data" / "auth_state.json"
        ss_state = context.storage_state()
        auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    return False


def run():
    print("=" * 70)
    print("  Quick Device Page Scan")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    all_pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    device_pages = [p for p in all_pages if p.get("module") == "device"]
    print(f"  Pages: {len(device_pages)}")

    store = KnowledgeGraphStore(db_path=str(PROJECT_ROOT / "data" / "site_map.db"))

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try: ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except: pass
    context = browser.new_context(**ctx_kw)
    page = context.new_page()

    page.goto(device_pages[0]["url"], wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    if "/auth/login" in page.url:
        if not do_login(page, context):
            print("  Login failed!")
            browser.close()
            pw.stop()
            store.close()
            return
        page.goto(device_pages[0]["url"], wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    print(f"  Logged in: {page.title()}")

    results = []
    for i, p in enumerate(device_pages, 1):
        url = p["url"]
        title = p["title"]
        print(f"\n  [{i}/{len(device_pages)}] {title}", end="", flush=True)

        try:
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2000)
            close_any_dialog(page, timeout=500)

            if "/auth/login" in page.url:
                if not do_login(page, context):
                    print(" -> auth failed")
                    break
                page.goto(url, wait_until="load", timeout=15000)
                page.wait_for_timeout(2000)

            # Screenshot
            page.screenshot(path=str(OUTPUT_DIR / f"{now_str}_dev_{i:02d}.png"))

            # Quick stats
            stats = page.evaluate("""() => {
                const btns = document.querySelectorAll('button, [role="button"]');
                const inputs = document.querySelectorAll('input, select, textarea');
                const tables = document.querySelectorAll('table, .vxe-table');
                const rows = document.querySelectorAll('.vxe-body--row, table tbody tr');
                const tags = document.querySelectorAll('.ant-tag, [class*="tag"]');
                return {
                    buttons: btns.length, inputs: inputs.length,
                    tables: tables.length, rows: rows.length, tags: tags.length,
                };
            }""")

            # Get page type hint
            has_table = stats["rows"] > 0
            has_form = stats["inputs"] > 3
            page_type = "list" if has_table else ("form" if has_form else "other")

            store.add_page_node(url=url, title=title, page_type=page_type,
                element_count=stats["buttons"] + stats["inputs"],
                depth_score=min((stats["buttons"] + stats["inputs"]) / 20, 1.0))

            results.append({"url": url, "title": title, "status": "ok",
                "page_type": page_type, **stats})
            print(f" -> {page_type} b={stats['buttons']} i={stats['inputs']} r={stats['rows']}")

        except Exception as e:
            results.append({"url": url, "title": title, "status": "error", "error": str(e)[:80]})
            print(f" -> ERROR: {str(e)[:50]}")

    # Summary
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)

    ok = [r for r in results if r.get("status") == "ok"]
    print(f"\n  Total: {len(results)} | OK: {len(ok)} | Error: {len(results) - len(ok)}")

    if ok:
        types = {}
        for r in ok:
            t = r.get("page_type", "unknown")
            types[t] = types.get(t, 0) + 1
        print(f"  Types: {types}")

        ok.sort(key=lambda x: x.get("rows", 0), reverse=True)
        print(f"\n  Top pages by data rows:")
        for r in ok[:10]:
            print(f"    {r['rows']:>4} rows | {r['title'][:25]:<25} | {r['page_type']} | b={r['buttons']} i={r['inputs']}")

    report = {"timestamp": datetime.now().isoformat(), "module": "device", "results": results}
    report_path = OUTPUT_DIR / f"{now_str}_device_quick.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    store.close()


if __name__ == "__main__":
    run()
