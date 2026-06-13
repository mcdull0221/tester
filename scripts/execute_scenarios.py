#!/usr/bin/env python
"""Execute saved scenarios with POKB + VL hybrid mode."""
import os
import sys
import json
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from dotenv import load_dotenv
load_dotenv(override=True)

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from playwright.sync_api import sync_playwright

TARGET_URL = "https://app.example.com/#/device/list/iot"


def main():
    print("=" * 60)
    print("Execute Scenarios with POKB + VL Hybrid Mode")
    print("=" * 60)

    from src.storage.case_store import CaseStore
    from src.agents.executor_handler import ExecutorHandler
    from src.drivers.pokb import PageObjectKB
    from src.storage.execution_store import ExecutionStore
    from unittest.mock import MagicMock

    # Initialize
    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)
    execution_store = ExecutionStore(db_path=db_path)
    pokb = PageObjectKB(db_path="data/pokb.db")

    executor = ExecutorHandler(
        agent=MagicMock(),
        case_store=case_store,
        pokb=pokb,
        execution_store=execution_store,
    )

    # Load only the 3 newly saved exploration scenarios
    target_ids = ["TC-20260613-0004", "TC-20260613-0005", "TC-20260613-0006"]
    cases = []
    for cid in target_ids:
        c = case_store.get(cid)
        if c:
            cases.append(c)
    print(f"\nFound {len(cases)} exploration scenarios to execute")

    if not cases:
        print("No scenarios to execute")
        return

    # Launch browser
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

    # Navigate to target
    print(f"\nOpening: {TARGET_URL}")
    page.goto(TARGET_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Check login - handle both login and QR code login
    current_url = page.url
    if '/auth/login' in current_url or '/auth/qrcode-login' in current_url:
        # Navigate to manual login page
        login_url = "https://app.example.com/#/auth/login"
        print(f"\nRedirected to login. Switching to manual login: {login_url}")
        page.goto(login_url, wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)

        print(">>> Please LOGIN in the browser (120 seconds) <<<")
        start_time = time.time()
        while time.time() - start_time < 120:
            current_url = page.url
            if '/auth/login' not in current_url and '/auth/qrcode-login' not in current_url:
                print("Login OK!")
                # Save auth state
                try:
                    storage_state = context.storage_state()
                    auth_path.write_text(json.dumps(storage_state, ensure_ascii=False, indent=2), encoding='utf-8')
                except:
                    pass
                break
            time.sleep(2)

        # Navigate to target after login
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
    else:
        print("Already logged in!")

    print(f"Page: {page.title()}")

    # Execute scenarios
    results = []
    for i, case in enumerate(cases, 1):
        print(f"\n{'='*60}")
        print(f"[{i}/{len(cases)}] {case.test_item[:50]}")
        print(f"{'='*60}")

        # Navigate to page
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

        # Execute with hybrid mode
        exec_result = executor.execute(case, runner_mode="hybrid", page=page)
        result = exec_result["result"]

        results.append({
            "case_id": case.case_id,
            "test_item": case.test_item,
            "priority": case.priority,
            "result": result.result,
            "runner": result.runner_used,
            "steps": len(result.step_results),
            "passed": sum(1 for s in result.step_results if s.result == "通过"),
        })

        tag = "PASS" if result.result == "通过" else "FAIL"
        print(f"\n  => {tag} ({result.runner_used})")

    # Summary
    print(f"\n{'='*60}")
    print("EXECUTION SUMMARY")
    print(f"{'='*60}")

    passed = sum(1 for r in results if r["result"] == "通过")
    failed = sum(1 for r in results if r["result"] == "失败")
    total = len(results)

    print(f"Total: {total} | Passed: {passed} | Failed: {failed}")
    if total > 0:
        print(f"Pass Rate: {passed/total*100:.0f}%")

    print(f"\nDetails:")
    for r in results:
        tag = "PASS" if r["result"] == "通过" else "FAIL"
        print(f"  [{tag}] {r['case_id']}: {r['test_item'][:30]} ({r['runner']}, {r['passed']}/{r['steps']} steps)")

    # Cleanup
    browser.close()
    pw.stop()
    case_store.close()
    execution_store.close()
    pokb.close()

    # Save results
    out = PROJECT_ROOT / "data" / "scenario_execution_results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResults saved: {out}")


if __name__ == "__main__":
    main()
