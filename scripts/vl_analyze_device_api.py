#!/usr/bin/env python
"""
VL analysis of device module pages via API (no browser login needed).
Fetches page data via API, takes headless screenshots, analyzes with VL.
"""
import os, sys, json, time, base64
from pathlib import Path
from datetime import datetime
from urllib import request as url_request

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

OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"


def get_token():
    """Get fresh API token."""
    payload = json.dumps({"username": os.getenv("TEST_USERNAME", ""), "password": os.getenv("TEST_PASSWORD", "")}).encode("utf-8")
    req = url_request.Request(
        "https://api.example.com/star_tian_xuan/sys/auth/login",
        data=payload,
        headers={"Content-Type": "application/json", "Origin": "https://app.example.com"}
    )
    resp = url_request.urlopen(req, timeout=10)
    body = json.loads(resp.read().decode("utf-8"))
    return body["data"]["access_token"]


def run():
    print("=" * 70)
    print("  VL Analysis - Device Module (API + Headless)")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Get token
    token = get_token()
    print(f"  Token: {token[:10]}...")

    # Load device pages
    all_pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    device_pages = [p for p in all_pages if p.get("module") == "device"]
    print(f"  Device pages: {len(device_pages)}")

    # Initialize
    vision = VisionExplorer(headless=True)
    designer = TestDesigner()
    store = KnowledgeGraphStore(db_path=str(PROJECT_ROOT / "data" / "site_map.db"))

    # Start headless browser with token pre-loaded
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=True)
    context = browser.new_context(viewport={"width": 1920, "height": 1080})

    # Set token via init script
    init_script = (
        "() => {"
        "  try {"
        "    localStorage.setItem('fk-web-play-1.0.0-prod-core-access', JSON.stringify({value: {"
        "      accessToken: '" + token + "', accessCodes: [], accessMenus: [], accessRoutes: [],"
        "      isAccessChecked: true, loginExpired: false"
        "    }}));"
        "    localStorage.setItem('fk-web-play-1.0.0-prod-core-user', JSON.stringify({value: {"
        "      userInfo: {username: 'admin', realName: 'admin'}, userRoles: ['super']"
        "    }}));"
        "  } catch(e) {}"
        "}"
    )
    context.add_init_script(init_script)

    # Intercept API calls
    def handle_route(route):
        url = route.request.url
        if "api.example.com" in url:
            headers = dict(route.request.headers)
            headers["authorization"] = token
            route.continue_(headers=headers)
        else:
            route.continue_()

    context.route("**/*", handle_route)

    page = context.new_page()

    # Analyze each page
    results = []
    for i, p in enumerate(device_pages, 1):
        url = p["url"]
        title = p["title"]
        print(f"\n  [{i}/{len(device_pages)}] {title}")

        try:
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(3000)

            # Check if redirected to login
            if "/auth/login" in page.url or "/auth/qrcode-login" in page.url:
                print(f"    -> Redirected to login")
                results.append({"url": url, "title": title, "status": "auth_required"})
                continue

            # Screenshot
            screenshot = page.screenshot()
            screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")

            # Save screenshot
            ss_path = OUTPUT_DIR / f"{now_str}_device_{i:02d}.png"
            with open(ss_path, "wb") as f:
                f.write(screenshot)

            # VL analyze
            prompt = vision.build_analysis_prompt(url, [])
            analysis = vision.call_vl(screenshot_b64, prompt)

            if analysis:
                page_type = analysis.get("page_type", "unknown")
                elements = analysis.get("visible_elements", [])
                anomalies = analysis.get("anomalies", [])
                summary = analysis.get("page_summary", "")

                store.add_page_node(
                    url=url, title=title, page_type=page_type,
                    element_count=len(elements),
                    depth_score=vision.calculate_depth_score(len(elements)),
                )

                cases = designer.design_cases_from_snapshot(analysis)
                for case in cases:
                    store.add_test_case(
                        name=case.get("name", ""), priority=case.get("priority", "P1"),
                        source="exploration",
                        steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                        exploration_path=json.dumps(["device", title], ensure_ascii=False),
                        page_url=url,
                    )

                result = {
                    "url": url, "title": title, "status": "ok",
                    "page_type": page_type, "elements": len(elements),
                    "anomalies": len(anomalies), "cases": len(cases),
                    "summary": summary,
                }
                results.append(result)

                print(f"    type={page_type} elements={len(elements)} cases={len(cases)}")
                if summary:
                    print(f"    {summary[:80]}")
            else:
                print(f"    -> VL failed")
                results.append({"url": url, "title": title, "status": "vl_failed"})

        except Exception as e:
            print(f"    -> ERROR: {str(e)[:80]}")
            results.append({"url": url, "title": title, "status": "error"})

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

    # Save report
    report = {"timestamp": datetime.now().isoformat(), "module": "device", "results": results}
    report_path = OUTPUT_DIR / f"{now_str}_device_api_analysis.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    store.close()


if __name__ == "__main__":
    run()
