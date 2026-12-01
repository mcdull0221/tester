#!/usr/bin/env python
"""Quick site mapper with login."""
import os, sys, json, time
from pathlib import Path

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from playwright.sync_api import sync_playwright
from dotenv import load_dotenv
load_dotenv(override=True)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

BASE_URL = "https://app.example.com"
OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def run():
    print("Starting browser...")
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    context = browser.new_context(viewport={"width": 1920, "height": 1080})
    page = context.new_page()

    page.goto(f"{BASE_URL}/#/operation/activityMaterial/list", wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)
    print(f"URL: {page.url}")

    if '/auth/login' in page.url or '/auth/qrcode-login' in page.url:
        page.goto(f"{BASE_URL}/#/auth/login", wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("Please LOGIN in browser (180s)...")
        t0 = time.time()
        while time.time() - t0 < 180:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                print("Login detected!")
                page.goto(f"{BASE_URL}/#/operation/activityMaterial/list", wait_until="load", timeout=30000)
                page.wait_for_timeout(3000)
                auth_path = PROJECT_ROOT / "data" / "auth_state.json"
                ss_state = context.storage_state()
                auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding="utf-8")
                print(f"Auth saved! Cookies: {len(ss_state.get('cookies', []))}")
                break
            time.sleep(2)
        else:
            print("Login timeout!")
            browser.close()
            pw.stop()
            return

    print(f"Logged in: {page.title()}")

    # Get top nav
    top_nav = page.evaluate("""() => {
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
    }""")
    print(f"Modules: {top_nav}")

    all_pages = {}

    for nav_text in top_nav:
        print(f"\n--- {nav_text} ---")
        try:
            nav_loc = page.get_by_text(nav_text, exact=False).first
            if nav_loc.is_visible():
                nav_loc.click()
                page.wait_for_timeout(2000)
        except:
            continue

        sidebar = page.evaluate("""() => {
            const items = [];
            const seen = new Set();
            document.querySelectorAll('li.vben-menu-item, li.vben-sub-menu').forEach(el => {
                const text = el.innerText.trim().split('\\n')[0].trim();
                if (text && !seen.has(text) && text.length < 30) {
                    seen.add(text);
                    items.push({text, is_submenu: el.classList.contains('vben-sub-menu')});
                }
            });
            return items;
        }""")

        submenus = [s for s in sidebar if s['is_submenu']]
        leaves = [s for s in sidebar if not s['is_submenu']]

        for item in leaves:
            try:
                loc = page.get_by_text(item['text'], exact=False).first
                if loc.is_visible():
                    loc.click()
                    page.wait_for_timeout(1500)
                    url = page.url
                    if url not in all_pages:
                        all_pages[url] = {"title": item['text'], "module": nav_text}
                        print(f"  + {item['text']}")
            except:
                pass

        for sub in submenus:
            try:
                sub_loc = page.get_by_text(sub['text'], exact=False).first
                if sub_loc.is_visible():
                    sub_loc.click()
                    page.wait_for_timeout(1000)

                    children = page.evaluate("""() => {
                        const items = [];
                        const seen = new Set();
                        document.querySelectorAll('li.vben-menu-item').forEach(el => {
                            const text = el.innerText.trim().split('\\n')[0].trim();
                            if (text && !seen.has(text) && text.length < 30 && el.offsetParent !== null) {
                                seen.add(text);
                                items.push(text);
                            }
                        });
                        return items;
                    }""")

                    for child in children:
                        if child != sub['text']:
                            try:
                                c_loc = page.get_by_text(child, exact=False).first
                                if c_loc.is_visible():
                                    c_loc.click()
                                    page.wait_for_timeout(1500)
                                    url = page.url
                                    if url not in all_pages:
                                        all_pages[url] = {"title": child, "module": f"{nav_text} > {sub['text']}"}
                                        print(f"  + {child}")
                            except:
                                pass

                    sub_loc.click()
                    page.wait_for_timeout(300)
            except:
                pass

    print(f"\nTotal: {len(all_pages)} pages")

    # Summary
    print(f"\n{'#':<4} {'Title':<25} {'Module':<35} {'URL'}")
    print(f"{'-'*4} {'-'*25} {'-'*35} {'-'*40}")
    for i, (url, info) in enumerate(all_pages.items(), 1):
        print(f"{i:<4} {info['title'][:24]:<25} {info['module'][:34]:<35} {url[:40]}")

    # Save
    report = {
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "total_pages": len(all_pages),
        "pages": [{"url": u, "title": i["title"], "module": i["module"]} for u, i in all_pages.items()],
    }
    report_path = OUTPUT_DIR / "site_map_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nReport: {report_path}")

    browser.close()
    pw.stop()


if __name__ == "__main__":
    run()
