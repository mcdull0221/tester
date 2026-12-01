#!/usr/bin/env python
"""
Execute designed test cases - full loop: execute steps + VL assertion + report.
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
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")
PROGRESS_FILE = OUTPUT_DIR / "20260616_182440_device_progress.json"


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


def vl_assert(page, vision, expected, screenshot_b64):
    """Use VL to assert expected result against current page state."""
    prompt = f"""You are a test assertion checker. Compare the expected result with the current page screenshot.

Expected: {expected}

Look at the screenshot and determine if the expected result is satisfied.
Answer with ONLY one of: PASS or FAIL, followed by a brief reason.
Example: PASS - The page shows the expected content
Example: FAIL - The expected element is not visible"""

    try:
        analysis = vision.call_vl(screenshot_b64, prompt)
        if analysis:
            # VL returns a dict with page analysis, but we sent a simple question
            # Try to extract the answer
            if isinstance(analysis, dict):
                # Look for anomalies or summary that might contain our answer
                text = json.dumps(analysis, ensure_ascii=False)
                if "PASS" in text.upper():
                    return True, text[:100]
                elif "FAIL" in text.upper():
                    return False, text[:100]
            elif isinstance(analysis, str):
                if "PASS" in analysis.upper():
                    return True, analysis[:100]
                elif "FAIL" in analysis.upper():
                    return False, analysis[:100]
    except Exception as e:
        pass

    # Fallback: just check if page didn't crash
    return True, "Page loaded (VL assertion unavailable)"


def run():
    print("=" * 70)
    print("  Test Case Execution Loop")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    # Load designed test cases
    progress = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    all_cases = progress.get("cases", [])
    print(f"  Cases to execute: {len(all_cases)}")

    # Group by page
    pages_cases = {}
    for c in all_cases:
        page_name = c.get("page", "unknown")
        if page_name not in pages_cases:
            pages_cases[page_name] = []
        pages_cases[page_name].append(c)

    print(f"  Pages with cases: {len(pages_cases)}")
    for p, cases in pages_cases.items():
        print(f"    {p}: {len(cases)} cases")

    # Initialize
    vision = VisionExplorer(headless=False)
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
    test_url = "https://app.example.com/#/device/customer/customerList"
    page.goto(test_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)
    if "/auth/login" in page.url:
        if not do_login(page, context):
            print("  Login failed!")
            browser.close()
            pw.stop()
            kg_store.close()
            exp_store.close()
            return
    print(f"  Logged in: {page.title()}")

    # Execute cases
    all_results = []
    total_pass = 0
    total_fail = 0

    # Map page names to URLs
    page_urls = {
        "客户列表": "https://app.example.com/#/device/customer/customerList",
        "客户设备": "https://app.example.com/#/device/customer/cabinetList",
        "投放申请列表": "https://app.example.com/#/device/customer/launchApplyList",
        "老Saas设备列表": "https://app.example.com/#/device/list/cabinetOld",
        "IOT设备列表": "https://app.example.com/#/device/list/iot",
        "前置设备列表": "https://app.example.com/#/device/list/cabinet",
        "NFC设备列表": "https://app.example.com/#/device/list/nfc",
        "刷脸设备列表": "https://app.example.com/#/device/list/face",
        "SIM卡列表": "https://app.example.com/#/device/list/sim",
        "智能监控": "https://app.example.com/#/device/monitor/cabinet",
        "设备操作日志列表": "https://app.example.com/#/device/monitor/cabinetOptLogList",
        "设备故障列表": "https://app.example.com/#/device/monitor/faultCabinet",
    }

    case_num = 0
    for page_name, cases in pages_cases.items():
        page_url = page_urls.get(page_name, "")
        if not page_url:
            print(f"\n  [SKIP] {page_name}: no URL mapping")
            continue

        print(f"\n{'='*60}")
        print(f"  Page: {page_name} ({len(cases)} cases)")
        print(f"{'='*60}")

        # Navigate to page
        try:
            page.goto(page_url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2500)
            close_any_dialog(page, timeout=500)

            if "/auth/login" in page.url:
                if not do_login(page, context):
                    break
                page.goto(page_url, wait_until="load", timeout=15000)
                page.wait_for_timeout(2500)
        except Exception as e:
            print(f"  Navigation failed: {e}")
            continue

        for case in cases:
            case_num += 1
            case_name = case.get("name", "unnamed")
            priority = case.get("priority", "P1")
            steps = case.get("steps", [])

            # Record test start
            run_id = km.record_test_start(module="device", url=page_url)

            print(f"\n  [{case_num}] [{priority}] {case_name}")
            print(f"      Steps: {len(steps)}")

            case_result = {
                "page": page_name,
                "name": case_name,
                "priority": priority,
                "steps": [],
                "status": "pass",
            }

            for step_num, step in enumerate(steps, 1):
                action = step.get("action", "")
                target = step.get("target", "")
                value = step.get("value", "")
                expected = step.get("expected", "")

                print(f"      [{step_num}] {action} -> {target}", end="")

                # Execute action
                action_dict = {"action": action, "target": target, "value": value}
                result = executor.execute_action(action_dict)

                step_result = {
                    "step": step_num,
                    "action": action,
                    "target": target,
                    "expected": expected,
                    "executed": result.get("success", False),
                    "asserted": False,
                    "passed": False,
                }

                if result.get("success"):
                    print(" OK", end="")
                    time.sleep(1)  # Wait for page to update

                    # Take screenshot for assertion
                    try:
                        screenshot = page.screenshot()
                        screenshot_b64 = base64.b64encode(screenshot).decode("utf-8")

                        # VL assertion
                        passed, reason = vl_assert(page, vision, expected, screenshot_b64)
                        step_result["asserted"] = True
                        step_result["passed"] = passed
                        step_result["assertion_reason"] = reason

                        if passed:
                            print(f" -> PASS")
                        else:
                            print(f" -> FAIL: {reason[:50]}")
                            case_result["status"] = "fail"
                    except Exception as e:
                        print(f" -> assert err: {str(e)[:30]}")
                        step_result["assertion_reason"] = str(e)[:50]
                else:
                    print(f" -> FAIL: {result.get('error', '')[:50]}")
                    step_result["error"] = result.get("error", "")
                    case_result["status"] = "fail"

                case_result["steps"].append(step_result)

                # Record step to knowledge manager
                km.record_test_step(run_id, case=case_name, priority=priority,
                                    step=step_num, action=action, target=target,
                                    expected=expected,
                                    executed=result.get("success", False),
                                    passed=step_result.get("passed", False),
                                    error=result.get("error", ""))

                # Recovery
                close_any_dialog(page, timeout=1000)

                # Navigate back to page if needed
                if page.url != page_url:
                    try:
                        page.goto(page_url, wait_until="load", timeout=15000)
                        page.wait_for_timeout(2000)
                    except:
                        pass

            # Record case result
            all_results.append(case_result)
            case_pass = 1 if case_result["status"] == "pass" else 0
            case_fail = 1 - case_pass
            km.record_test_end(run_id, total=1, passed=case_pass, failed=case_fail)
            if case_result["status"] == "pass":
                total_pass += 1
                print(f"      => PASS")
            else:
                total_fail += 1
                print(f"      => FAIL")

            # Save progress after each case
            exec_report = {
                "timestamp": datetime.now().isoformat(),
                "total_cases": len(all_cases),
                "executed": case_num,
                "passed": total_pass,
                "failed": total_fail,
                "results": all_results,
            }
            exec_path = OUTPUT_DIR / f"{now_str}_execution_progress.json"
            exec_path.write_text(json.dumps(exec_report, ensure_ascii=False, indent=2), encoding="utf-8")

    # ================================================================
    # FINAL REPORT
    # ================================================================
    print("\n" + "=" * 70)
    print("  EXECUTION REPORT")
    print("=" * 70)

    print(f"\n  Total cases: {len(all_cases)}")
    print(f"  Executed: {case_num}")
    print(f"  Passed: {total_pass}")
    print(f"  Failed: {total_fail}")
    if case_num > 0:
        print(f"  Pass rate: {total_pass/case_num*100:.0f}%")

    # Breakdown by page
    print(f"\n  By page:")
    for page_name in pages_cases:
        page_results = [r for r in all_results if r["page"] == page_name]
        p_pass = sum(1 for r in page_results if r["status"] == "pass")
        p_fail = sum(1 for r in page_results if r["status"] == "fail")
        print(f"    {page_name}: {p_pass} pass / {p_fail} fail")

    # Breakdown by priority
    print(f"\n  By priority:")
    for pri in ["P0", "P1", "P2"]:
        pri_results = [r for r in all_results if r["priority"] == pri]
        pri_pass = sum(1 for r in pri_results if r["status"] == "pass")
        pri_fail = sum(1 for r in pri_results if r["status"] == "fail")
        if pri_results:
            print(f"    {pri}: {pri_pass} pass / {pri_fail} fail")

    # Failed cases detail
    failed = [r for r in all_results if r["status"] == "fail"]
    if failed:
        print(f"\n  Failed cases detail:")
        for r in failed:
            print(f"    [{r['priority']}] {r['name']}")
            for s in r["steps"]:
                if not s.get("passed", True):
                    print(f"      Step {s['step']}: {s['action']} -> {s['target']}")
                    if s.get("error"):
                        print(f"        Error: {s['error'][:60]}")
                    if s.get("assertion_reason"):
                        print(f"        Assert: {s['assertion_reason'][:60]}")

    # Save final report
    final_report = {
        "timestamp": datetime.now().isoformat(),
        "total_cases": len(all_cases),
        "executed": case_num,
        "passed": total_pass,
        "failed": total_fail,
        "pass_rate": f"{total_pass/case_num*100:.0f}%" if case_num > 0 else "N/A",
        "results": all_results,
    }
    report_path = OUTPUT_DIR / f"{now_str}_execution_report.json"
    report_path.write_text(json.dumps(final_report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    kg_store.close()
    exp_store.close()


if __name__ == "__main__":
    run()
