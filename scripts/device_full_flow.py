#!/usr/bin/env python
"""
Full exploration flow for any TianXuan module: VL analyze + design cases + execute.
Usage: python device_full_flow.py <module>
Example: python device_full_flow.py order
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
from src.explorers.vision_action_executor import VisionActionExecutor
from src.explorers.test_designer import TestDesigner
from src.storage.knowledge_graph_store import KnowledgeGraphStore
from src.storage.experiment_store import ExperimentStore
from src.agents.knowledge_manager import KnowledgeManager
from scripts.explore_utils import close_any_dialog, wait_for_page_stable

OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
PAGES_FILE = PROJECT_ROOT / "config" / "tianxuan_pages.json"

# Get module from command line
MODULE = sys.argv[1] if len(sys.argv) > 1 else "order"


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
    cx, cy = hb['x'] + hb['width']/2, hb['y'] + hb['height']/2
    end_x = tb['x'] + tb['width'] - hb['width']/2 - 2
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
        auth_path.write_text(json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    return False


def run():
    print("=" * 70)
    print("  Device Module: VL Analysis + Test Design + Execution")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    all_pages = json.loads(PAGES_FILE.read_text(encoding="utf-8"))
    module_pages = [p for p in all_pages if p.get("module") == MODULE]
    print(f"  Module: {MODULE} ({len(module_pages)} pages)")

    vision = VisionExplorer(headless=False)
    designer = TestDesigner()
    kg_store = KnowledgeGraphStore(db_path=str(PROJECT_ROOT / "data" / "site_map.db"))
    exp_store = ExperimentStore(db_path=str(PROJECT_ROOT / "data" / "experiment.db"))
    km = KnowledgeManager(knowledge_graph=kg_store, experiment_store=exp_store)

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try: ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except: pass
    context = browser.new_context(**ctx_kw)
    page = context.new_page()
    executor = VisionActionExecutor(page=page)

    # Login
    page.goto(module_pages[0]["url"], wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)
    if "/auth/login" in page.url:
        if not do_login(page, context):
            print("  Login failed!")
            browser.close()
            pw.stop()
            store.close()
            return
        page.goto(module_pages[0]["url"], wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
    print(f"  Logged in: {page.title()}")

    all_results = []
    all_cases = []

    # Load existing progress to resume
    progress_path = OUTPUT_DIR / f"*_device_progress.json"
    import glob as glob_mod
    existing = glob_mod.glob(str(OUTPUT_DIR / "*_device_progress.json"))
    if existing:
        try:
            latest = max(existing, key=lambda f: os.path.getmtime(f))
            prev = json.loads(Path(latest).read_text(encoding="utf-8"))
            all_results = prev.get("results", [])
            all_cases = prev.get("cases", [])
            processed_urls = {r["url"] for r in all_results}
            print(f"  Resuming: {len(all_results)} pages already done")
        except:
            processed_urls = set()
    else:
        processed_urls = set()

    for i, p in enumerate(module_pages, 1):
        url = p["url"]
        title = p["title"]

        # Skip if already processed
        if url in processed_urls:
            print(f"\n  [{i}/{len(module_pages)}] {title} (cached)")
            continue

        print(f"\n{'='*60}")
        print(f"  [{i}/{len(module_pages)}] {title}")
        print(f"{'='*60}")

        try:
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2500)
            close_any_dialog(page, timeout=500)

            if "/auth/login" in page.url:
                if not do_login(page, context):
                    break
                page.goto(url, wait_until="load", timeout=15000)
                page.wait_for_timeout(2500)

            # Step 1: Screenshot + VL analyze
            print("  [1] VL Analysis...")
            screenshot = page.screenshot()
            screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")
            ss_path = OUTPUT_DIR / f"{now_str}_dev_{i:02d}.png"
            with open(ss_path, "wb") as f:
                f.write(screenshot)

            prompt = vision.build_analysis_prompt(url, [])
            # Retry VL call with exponential backoff
            analysis = None
            for attempt in range(4):
                try:
                    analysis = vision.call_vl(screenshot_b64, prompt)
                    if analysis:
                        break
                except Exception as e:
                    if "429" in str(e) or "Rate limited" in str(e):
                        delay = 15 * (attempt + 1)  # 15s, 30s, 45s, 60s
                        print(f"    VL rate limited, waiting {delay}s (attempt {attempt+1}/4)...")
                        time.sleep(delay)
                    else:
                        print(f"    VL attempt {attempt+1} failed: {str(e)[:50]}")
                        if attempt < 3:
                            time.sleep(5)

            if not analysis:
                print("    VL failed, skipping")
                all_results.append({"url": url, "title": title, "status": "vl_failed"})
                continue

            page_type = analysis.get("page_type", "unknown")
            elements = analysis.get("visible_elements", [])
            anomalies = analysis.get("anomalies", [])
            suggested = analysis.get("suggested_actions", [])
            summary = analysis.get("page_summary", "")

            print(f"    type={page_type} elements={len(elements)} actions={len(suggested)}")
            if summary:
                print(f"    summary: {summary[:80]}")
            if anomalies:
                for a in anomalies[:2]:
                    print(f"    ! {a[:80]}")

            # Store page node + discovery
            km.record_page(url=url, title=title, page_type=page_type, element_count=len(elements))
            km.record_discovery(url=url, title=title, page_type=page_type, element_count=len(elements))

            # Record snapshot for change detection
            import hashlib
            page_hash = hashlib.md5(screenshot_b64[:1000].encode()).hexdigest()
            exp_store.upsert_snapshot(url=url, title=title, element_count=len(elements),
                                      screenshot_path=str(ss_path), page_hash=page_hash)

            # Record anomalies as bugs
            for anomaly in anomalies:
                km.knowledge_graph.add_bug(title=anomaly[:100], severity="minor",
                                            page_url=url, description=f"VL discovery: {anomaly[:200]}")

            # Step 2: Design test cases
            print("  [2] Designing test cases...")
            cases = designer.design_cases_from_snapshot(analysis)
            print(f"    Designed {len(cases)} cases")

            for case in cases:
                km.knowledge_graph.add_test_case(
                    name=case.get("name", ""), priority=case.get("priority", "P1"),
                    source="exploration",
                    steps_json=json.dumps(case.get("steps", []), ensure_ascii=False),
                    exploration_path=json.dumps([MODULE, title], ensure_ascii=False),
                    page_url=url)
                all_cases.append({"page": title, **case})

            # Step 3: Execute first suggested action
            print("  [3] Executing actions...")
            run_id = km.record_test_start(module=MODULE, url=url)
            action_results = []
            for j, action in enumerate(suggested[:3], 1):
                action_type = action.get("action", "")
                target = action.get("target", "")
                print(f"    [{j}] {action_type} -> {target}", end="")

                result = executor.execute_action(action)
                action_results.append(result)

                # Record step
                km.record_test_step(run_id, case=action.get("reason", f"action_{j}"),
                                    priority="P0", step=j, action=action_type,
                                    target=target, expected=action.get("expected", ""),
                                    executed=True, passed=result.get("success", False),
                                    error=result.get("error", ""))

                if result.get("success"):
                    print(" OK")
                    designer.record_exploration_result(url, action_type, target, True)
                else:
                    print(f" FAIL: {result.get('error', '')[:50]}")
                    designer.record_exploration_result(url, action_type, target, False)

                close_any_dialog(page, timeout=1000)
                wait_for_page_stable(page)

                # Navigate back if needed
                if page.url != url:
                    page.goto(url, wait_until="load", timeout=15000)
                    page.wait_for_timeout(2000)

            success_count = sum(1 for r in action_results if r.get("success"))
            fail_count = len(action_results) - success_count
            print(f"    Actions: {success_count}/{len(action_results)} success")

            # Record test end
            km.record_test_end(run_id, total=len(action_results),
                               passed=success_count, failed=fail_count)

            all_results.append({
                "url": url, "title": title, "status": "ok",
                "page_type": page_type, "elements": len(elements),
                "anomalies": len(anomalies), "cases": len(cases),
                "actions_success": success_count, "actions_total": len(action_results),
                "summary": summary,
            })

            # Save partial report after each page
            partial_report = {"timestamp": datetime.now().isoformat(), "module": "device",
                "processed": i, "total": len(module_pages),
                "results": all_results, "cases": all_cases}
            partial_path = OUTPUT_DIR / f"{now_str}_device_progress.json"
            partial_path.write_text(json.dumps(partial_report, ensure_ascii=False, indent=2), encoding="utf-8")

        except Exception as e:
            print(f"  ERROR: {str(e)[:80]}")
            all_results.append({"url": url, "title": title, "status": "error", "error": str(e)[:80]})

    # ================================================================
    # FINAL SUMMARY
    # ================================================================
    print("\n" + "=" * 70)
    print("  FINAL SUMMARY")
    print("=" * 70)

    ok = [r for r in all_results if r.get("status") == "ok"]
    total_cases = sum(r.get("cases", 0) for r in ok)
    total_actions = sum(r.get("actions_total", 0) for r in ok)
    success_actions = sum(r.get("actions_success", 0) for r in ok)

    print(f"\n  Pages analyzed: {len(ok)}/{len(all_results)}")
    print(f"  Test cases designed: {total_cases}")
    print(f"  Actions executed: {success_actions}/{total_actions} success")

    if ok:
        types = {}
        for r in ok:
            t = r.get("page_type", "unknown")
            types[t] = types.get(t, 0) + 1
        print(f"  Page types: {types}")

    # Print all designed cases
    if all_cases:
        print(f"\n  Test Cases ({len(all_cases)}):")
        for c in all_cases[:20]:
            print(f"    [{c.get('priority', 'P1')}] {c.get('name', '')[:40]} ({c.get('page', '')[:20]})")
        if len(all_cases) > 20:
            print(f"    ... and {len(all_cases) - 20} more")

    # Save report
    report = {
        "timestamp": datetime.now().isoformat(),
        "module": "device",
        "pages_analyzed": len(ok),
        "total_cases": total_cases,
        "actions_executed": f"{success_actions}/{total_actions}",
        "results": all_results,
        "cases": all_cases,
    }
    report_path = OUTPUT_DIR / f"{now_str}_device_full.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    # Knowledge graph stats
    all_pages_stored = store.list_all_pages()
    print(f"  Knowledge graph: {len(all_pages_stored)} pages")

    browser.close()
    pw.stop()
    kg_store.close()
    exp_store.close()


if __name__ == "__main__":
    run()
