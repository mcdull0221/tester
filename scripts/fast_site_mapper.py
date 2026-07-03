#!/usr/bin/env python
"""
Fast site mapper - discovers all pages without VL analysis first.
Then optionally does VL analysis in batches.
"""
import os, sys, json, time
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
from scripts.explore_utils import close_any_dialog

BASE_URL = "https://app.example.com"
OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")


def ss(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=False)
    return path


def get_top_nav_items(page):
    js = """() => {
        const items = [];
        const seen = new Set();
        document.querySelectorAll('li.dark.vben-menu-item').forEach(el => {
            const text = el.innerText.trim().split('\\n')[0].trim();
            if (text && !seen.has(text) && text.length < 20) {
                seen.add(text);
                items.push(text);
            }
        });
        return items;
    }"""
    return page.evaluate(js)


def get_sidebar_items(page):
    js = """() => {
        const items = [];
        const seen = new Set();
        document.querySelectorAll('li.vben-menu-item, li.vben-sub-menu').forEach(el => {
            const text = el.innerText.trim().split('\\n')[0].trim();
            if (text && !seen.has(text) && text.length < 30) {
                seen.add(text);
                items.push({
                    text: text,
                    is_submenu: el.classList.contains('vben-sub-menu'),
                });
            }
        });
        return items;
    }"""
    return page.evaluate(js)


def click_and_get_url(page, text):
    try:
        loc = page.get_by_text(text, exact=False).first
        if loc.is_visible():
            loc.click()
            page.wait_for_timeout(1500)
            return page.url
    except:
        pass
    return None


def run():
    print("=" * 70)
    print("  TianXuan SPA - Fast Site Mapper")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try: ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except: pass
    context = browser.new_context(**ctx_kw)
    page = context.new_page()

    # Navigate
    page.goto(f"{BASE_URL}/#/operation/activityMaterial/list", wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    if '/auth/login' in page.url or '/auth/qrcode-login' in page.url:
        page.goto(f"{BASE_URL}/#/auth/login", wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("\n  >>> Please LOGIN (60s) <<<\n")
        t0 = time.time()
        while time.time() - t0 < 60:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                try:
                    auth_path.write_text(json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding='utf-8')
                except: pass
                break
            time.sleep(2)

    print(f"  Page: {page.title()}")

    # ================================================================
    # PHASE 1: Discover all pages (fast, no VL)
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 1: Page Discovery (no VL)")
    print("=" * 70)

    top_nav = get_top_nav_items(page)
    print(f"  Top navigation: {top_nav}")

    all_pages = {}

    for nav_text in top_nav:
        print(f"\n  [{nav_text}]")
        nav_loc = page.get_by_text(nav_text, exact=False).first
        if not nav_loc.is_visible():
            continue
        nav_loc.click()
        page.wait_for_timeout(2000)

        sidebar = get_sidebar_items(page)
        submenus = [s for s in sidebar if s['is_submenu']]
        leaves = [s for s in sidebar if not s['is_submenu']]

        # Click leaves
        for item in leaves:
            url = click_and_get_url(page, item['text'])
            if url and url not in all_pages:
                all_pages[url] = {'title': item['text'], 'module': nav_text}
                print(f"    + {item['text']}")

        # Expand submenus
        for sub in submenus:
            sub_loc = page.get_by_text(sub['text'], exact=False).first
            if sub_loc.is_visible():
                sub_loc.click()
                page.wait_for_timeout(1000)

                children = get_sidebar_items(page)
                for child in children:
                    if not child['is_submenu'] and child['text'] != sub['text']:
                        url = click_and_get_url(page, child['text'])
                        if url and url not in all_pages:
                            all_pages[url] = {'title': child['text'], 'module': f"{nav_text} > {sub['text']}"}
                            print(f"    + {child['text']}")

                sub_loc.click()
                page.wait_for_timeout(300)

    print(f"\n  Total: {len(all_pages)} pages discovered")

    # ================================================================
    # PHASE 2: Screenshot each page (fast, no VL)
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 2: Screenshot Each Page")
    print("=" * 70)

    for i, (url, info) in enumerate(all_pages.items(), 1):
        print(f"  [{i}/{len(all_pages)}] {info['title']}")
        try:
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2000)
            close_any_dialog(page, timeout=500)
            ss(page, f"{i:02d}_{info['title'][:15]}")
            info['screenshot'] = True

            # Quick element count
            count = page.evaluate("() => document.querySelectorAll('button, input, select, a[href], table').length")
            info['element_count'] = count
        except Exception as e:
            print(f"    Error: {e}")
            info['screenshot'] = False

    # ================================================================
    # PHASE 3: Summary
    # ================================================================
    print("\n" + "=" * 70)
    print("  SITE MAP SUMMARY")
    print("=" * 70)

    print(f"\n  Total pages: {len(all_pages)}")
    print(f"\n  {'#':<4} {'Title':<25} {'Module':<30} {'Elements':<8} {'URL'}")
    print(f"  {'-'*4} {'-'*25} {'-'*30} {'-'*8} {'-'*40}")

    for i, (url, info) in enumerate(all_pages.items(), 1):
        elements = info.get('element_count', '?')
        print(f"  {i:<4} {info['title'][:24]:<25} {info['module'][:29]:<30} {str(elements):<8} {url[:40]}")

    # Group by module
    modules = {}
    for url, info in all_pages.items():
        mod = info['module']
        if mod not in modules:
            modules[mod] = []
        modules[mod].append(info['title'])

    print(f"\n  Pages by module:")
    for mod, pages in sorted(modules.items()):
        print(f"    {mod}: {len(pages)} pages - {pages}")

    # Save report
    report = {
        "timestamp": datetime.now().isoformat(),
        "base_url": BASE_URL,
        "total_pages": len(all_pages),
        "pages": [{"url": url, "title": info['title'], "module": info['module'],
                   "elements": info.get('element_count', 0)} for url, info in all_pages.items()],
        "modules": {mod: pages for mod, pages in modules.items()},
    }
    report_path = OUTPUT_DIR / f"{now_str}_site_map.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()


if __name__ == "__main__":
    run()
