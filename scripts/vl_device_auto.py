#!/usr/bin/env python
"""
VL analysis of device module - with auto-login.
Uses the working slider login approach.
"""
import os, sys, json, time, base64, math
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
from src.explorers.vision_explorer import VisionExplorer
from src.explorers.test_designer import TestDesigner
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from scripts.explore_utils import close_any_dialog

OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"


def do_login(page, context):
    """Auto-login with slider captcha."""
    page.goto("https://app.example.com/#/auth/login", wait_until="load", timeout=15000)
    page.wait_for_timeout(3000)

    if '/auth/login' not in page.url:
        return True  # Already logged in

    print("  Logging in...")
    # Tenant
    page.locator('button:has-text("Super")').click()
    page.wait_for_timeout(1000)
    opts = page.locator('[role="option"]')
    if opts.count() > 0:
        opts.first.click()
        page.wait_for_timeout(500)

    # Credentials
    page.locator('input[placeholder*="用户"]').first.fill(os.getenv('TEST_USERNAME', ''))
    page.wait_for_timeout(200)
    page.locator('input[placeholder*="密码"]').fill(os.getenv('TEST_PASSWORD', ''))
    page.wait_for_timeout(200)

    # Slider
    cdp = context.new_cdp_session(page)
    handle = page.locator('[name="captcha-action"]')
    hb = handle.bounding_box()
    track = page.locator('#v-5-form-item')
    tb = track.bounding_box()

    handle_center_x = hb['x'] + hb['width'] / 2
    handle_center_y = hb['y'] + hb['height'] / 2
    end_x = tb['x'] + tb['width'] - hb['width'] / 2 - 2
    drag_distance = end_x - handle_center_x

    cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": handle_center_x, "y": handle_center_y, "button": "left", "clickCount": 1})
    page.wait_for_timeout(50)

    steps = 80
    for i in range(1, steps + 1):
        progress = i / steps
        eased = (1 - math.cos(progress * math.pi)) / 2
        cx = handle_center_x + drag_distance * eased
        cy = handle_center_y + math.sin(progress * math.pi * 6) * 1.5
        cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": cx, "y": cy, "button": "left"})
        page.wait_for_timeout(18)

    page.wait_for_timeout(100)
    cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": end_x, "y": handle_center_y, "button": "left", "clickCount": 1})
    page.wait_for_timeout(2000)
    cdp.detach()

    # Login
    page.locator('button:has-text("登录")').click()
    page.wait_for_timeout(5000)

    if '/auth/login' not in page.url:
        # Save auth state
        auth_path = PROJECT_ROOT / "data" / "auth_state.json"
        ss_state = context.storage_state()
        auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    return False


def run():
    print("=" * 70)
    print("  VL Analysis - Device Module")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    all_pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    device_pages = [p for p in all_pages if p.get("module") == "device"]
    print(f"  Device pages: {len(device_pages)}")

    vision = VisionExplorer(headless=False)
    designer = TestDesigner()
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

    # Check login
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

    # Analyze each page
    results = []
    for i, p in enumerate(device_pages, 1):
        url = p["url"]
        title = p["title"]
        print(f"\n  [{i}/{len(device_pages)}] {title}")

        try:
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2500)
            close_any_dialog(page, timeout=500)

            if "/auth/login" in page.url:
                print(f"    -> Auth expired")
                if not do_login(page, context):
                    break
                page.goto(url, wait_until="load", timeout=15000)
                page.wait_for_timeout(2500)

            screenshot = page.screenshot()
            screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")

            prompt = vision.build_analysis_prompt(url, [])
            analysis = vision.call_vl(screenshot_b64, prompt)

            if analysis:
                page_type = analysis.get("page_type", "unknown")
                elements = analysis.get("visible_elements", [])
                anomalies = analysis.get("anomalies", [])
                summary = analysis.get("page_summary", "")

                store.add_page_node(url=url, title=title, page_type=page_type,
                    element_count=len(elements), depth_score=vision.calculate_depth_score(len(elements)))

                cases = designer.design_cases_from_snapshot(analysis)
                for case in cases:
                    store.add_test_case(name=case.get("name", ""), priority=case.get("priority", "P1"),
                        source="exploration",
                        steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                        exploration_path=json.dumps(["device", title], ensure_ascii=False),
                        page_url=url)

                result = {"url": url, "title": title, "status": "ok", "page_type": page_type,
                    "elements": len(elements), "anomalies": len(anomalies), "cases": len(cases), "summary": summary}
                results.append(result)
                print(f"    type={page_type} elements={len(elements)} cases={len(cases)}")
                if summary: print(f"    {summary[:80]}")
            else:
                results.append({"url": url, "title": title, "status": "vl_failed"})
                print(f"    -> VL failed")

        except Exception as e:
            results.append({"url": url, "title": title, "status": "error"})
            print(f"    -> ERROR: {str(e)[:80]}")

    # Summary
    print("\n" + "=" * 70)
    print("  SUMMARY")
    print("=" * 70)

    ok = [r for r in results if r.get("status") == "ok"]
    print(f"\n  Total: {len(results)} | Analyzed: {len(ok)} | Failed: {len(results) - len(ok)}")

    if ok:
        types = {}
        for r in ok:
            t = r.get("page_type", "unknown")
            types[t] = types.get(t, 0) + 1
        print(f"\n  Page types: {types}")
        total_cases = sum(r.get("cases", 0) for r in ok)
        total_anomalies = sum(r.get("anomalies", 0) for r in ok)
        print(f"  Cases: {total_cases}, Anomalies: {total_anomalies}")

        ok.sort(key=lambda x: x.get("elements", 0), reverse=True)
        print(f"\n  Top complex pages:")
        for r in ok[:5]:
            print(f"    {r['elements']:>3} elements | {r['title'][:25]:<25} | {r['page_type']}")

    report = {"timestamp": datetime.now().isoformat(), "module": "device", "results": results}
    report_path = OUTPUT_DIR / f"{now_str}_device_vl.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    store.close()


if __name__ == "__main__":
    run()
