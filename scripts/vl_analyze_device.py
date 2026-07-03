#!/usr/bin/env python
"""
VL analysis of all device module pages.
Visits each page, screenshots, sends to VL model, stores in knowledge graph.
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
from src.explorers.vision_explorer import VisionExplorer
from src.explorers.test_designer import TestDesigner
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from scripts.explore_utils import close_any_dialog

OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"


def ss(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=False)
    return path


def run():
    print("=" * 70)
    print("  VL Analysis - Device Module (35 pages)")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Load device pages
    all_pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    device_pages = [p for p in all_pages if p.get("module") == "device"]
    print(f"  Device pages: {len(device_pages)}")

    # Initialize components
    vision = VisionExplorer(headless=False)
    designer = TestDesigner()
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

    # Check login
    page.goto(device_pages[0]["url"], wait_until="load", timeout=30000)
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
    # VL Analyze each device page
    # ================================================================
    print("\n" + "=" * 70)
    print("  VL ANALYSIS")
    print("=" * 70)

    results = []
    for i, p in enumerate(device_pages, 1):
        url = p["url"]
        title = p["title"]
        print(f"\n  [{i}/{len(device_pages)}] {title}")

        try:
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2500)
            close_any_dialog(page, timeout=500)

            # Check login
            if "/auth/login" in page.url:
                print(f"    -> Auth expired, stopping")
                break

            # Screenshot
            screenshot = page.screenshot()
            screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")
            ss(page, f"device_{i:02d}_{title[:15]}")

            # VL analyze
            prompt = vision.build_analysis_prompt(url, [])
            analysis = vision.call_vl(screenshot_b64, prompt)

            if analysis:
                page_type = analysis.get("page_type", "unknown")
                elements = analysis.get("visible_elements", [])
                nav_links = analysis.get("navigation_links", [])
                anomalies = analysis.get("anomalies", [])
                suggested = analysis.get("suggested_actions", [])
                summary = analysis.get("page_summary", "")

                # Update knowledge graph
                store.add_page_node(
                    url=url,
                    title=title,
                    page_type=page_type,
                    element_count=len(elements),
                    depth_score=vision.calculate_depth_score(
                        len(elements),
                        has_form=any(e.get("type") == "input" for e in elements),
                        has_modal=any(e.get("type") == "modal" for e in elements),
                    ),
                )

                # Design test cases
                cases = designer.design_cases_from_snapshot(analysis)
                for case in cases:
                    store.add_test_case(
                        name=case.get("name", ""),
                        priority=case.get("priority", "P1"),
                        source="exploration",
                        steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                        exploration_path=json.dumps(["device", title], ensure_ascii=False),
                        page_url=url,
                    )

                # Record anomalies
                for anomaly in anomalies:
                    store.add_bug(title=anomaly, severity="minor", page_url=url, description="VL discovery")

                result = {
                    "url": url, "title": title, "status": "ok",
                    "page_type": page_type, "elements": len(elements),
                    "nav_links": len(nav_links), "anomalies": len(anomalies),
                    "cases": len(cases), "summary": summary,
                }
                results.append(result)

                print(f"    type={page_type} elements={len(elements)} cases={len(cases)} anomalies={len(anomalies)}")
                if summary:
                    print(f"    summary: {summary[:80]}")
                if anomalies:
                    for a in anomalies[:2]:
                        print(f"    ! {a[:80]}")
            else:
                print(f"    -> VL analysis failed")
                results.append({"url": url, "title": title, "status": "vl_failed"})

        except Exception as e:
            print(f"    -> ERROR: {str(e)[:80]}")
            results.append({"url": url, "title": title, "status": "error", "error": str(e)[:80]})

    # ================================================================
    # Summary
    # ================================================================
    print("\n" + "=" * 70)
    print("  DEVICE MODULE ANALYSIS SUMMARY")
    print("=" * 70)

    ok = [r for r in results if r.get("status") == "ok"]
    print(f"\n  Total: {len(results)} | Analyzed: {len(ok)} | Failed: {len(results) - len(ok)}")

    if ok:
        # Page type distribution
        types = {}
        for r in ok:
            t = r.get("page_type", "unknown")
            types[t] = types.get(t, 0) + 1
        print(f"\n  Page types:")
        for t, c in sorted(types.items(), key=lambda x: -x[1]):
            print(f"    {t}: {c}")

        # Total test cases
        total_cases = sum(r.get("cases", 0) for r in ok)
        total_anomalies = sum(r.get("anomalies", 0) for r in ok)
        print(f"\n  Test cases designed: {total_cases}")
        print(f"  Anomalies discovered: {total_anomalies}")

        # Most complex pages
        ok.sort(key=lambda x: x.get("elements", 0), reverse=True)
        print(f"\n  Most complex pages:")
        for r in ok[:5]:
            print(f"    {r['elements']:>3} elements | {r['title'][:25]:<25} | {r['page_type']}")

        # All anomalies
        all_anomalies = []
        for r in ok:
            if r.get("anomalies", 0) > 0:
                all_anomalies.append(f"  {r['title']}: {r.get('anomalies', 0)} anomalies")
        if all_anomalies:
            print(f"\n  Pages with anomalies:")
            for a in all_anomalies:
                print(f"    {a}")

    # Save report
    report = {
        "timestamp": datetime.now().isoformat(),
        "module": "device",
        "total": len(results),
        "analyzed": len(ok),
        "results": results,
    }
    report_path = OUTPUT_DIR / f"{now_str}_device_vl_analysis.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    # Knowledge graph stats
    all_stored = store.list_all_pages()
    print(f"  Knowledge graph: {len(all_stored)} pages total")

    browser.close()
    pw.stop()
    store.close()


if __name__ == "__main__":
    run()
