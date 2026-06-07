"""Phase 0 Runner — Seed POKB → Create Test Cases → Execute → Report

Phase 0 Step 2: Native Playwright (no AI), hardcoded selectors from POKB.
Target: 3 test cases 100% pass against the login page.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.drivers.pokb import PageObjectKB
from src.drivers.web_driver import WebTestRunner
from src.utils.logger import setup_logger
from scripts.seed_phase0_data import seed_pokb, create_test_cases
from loguru import logger

# ── Configuration ──────────────────────────────────────────

TARGET_URL = "https://app.example.com/#/auth/login"
HEADLESS = True          # Set False to watch the browser
SLOW_MO = 0              # Set 500 for debug (ms delay between actions)


def print_header(title: str):
    """Print a formatted section header."""
    line = "=" * 60
    print(f"\n{line}")
    print(f"  {title}")
    print(f"{line}")


def print_result(case_id: str, result: str, duration_ms: int,
                 steps: int, heal_events: int, fail_reason: str = ""):
    """Print a single test case result."""
    icon = {'通过': '[PASS]', '失败': '[FAIL]', '错误': '[ERR]', '阻塞': '[BLOCK]'}.get(result, '[???]')
    print(f"\n  {icon} [{case_id}] {result}  ({duration_ms}ms, {steps} steps, {heal_events} heals)")
    if fail_reason:
        print(f"     Fail reason: {fail_reason[:200]}")


def main():
    setup_logger(level="INFO")

    print_header("Phase 0 - Self-Healing Engine Validation")
    print(f"  Target URL: {TARGET_URL}")
    print(f"  Headless: {HEADLESS}")

    # ── Step 1: Initialize POKB ────────────────────────────
    print_header("Step 1: Seed POKB (Page Object Knowledge Base)")
    pokb = PageObjectKB("data/pokb.db")

    # Clean existing POKB data for fresh start
    pokb._conn.execute("DELETE FROM page_objects")
    pokb._conn.commit()
    logger.info("Cleared old POKB data")

    seed_pokb(pokb)

    all_entries = pokb.list_all()
    print(f"\n  POKB entries: {len(all_entries)}")
    for entry in all_entries:
        print(f"    - {entry['element_name']:12s} -> {entry['primary_selector']}")

    # ── Step 2: Create Test Cases ───────────────────────────
    print_header("Step 2: Create Test Cases")
    cases = create_test_cases()

    print(f"\n  Test cases: {len(cases)}")
    for c in cases:
        steps_desc = [f"{s.step}. {s.action}" for s in c.test_steps]
        print(f"    [{c.case_id}] {c.priority} {c.test_item}")
        for sd in steps_desc:
            print(f"        {sd}")

    # ── Step 3: Execute Test Cases ──────────────────────────
    print_header("Step 3: Execute Test Cases")

    runner = WebTestRunner(
        pokb,
        headless=HEADLESS,
        viewport_width=1920,
        viewport_height=1080,
        screenshot_dir="data/screenshots",
    )

    results = []
    t0 = time.time()

    for i, case in enumerate(cases, 1):
        print(f"\n  [{i}/{len(cases)}] Running: {case.case_id}")
        result = runner.execute_case(case)
        results.append(result)
        print_result(
            case.case_id, result.result, result.duration_ms,
            len(result.step_results), result.self_heal_events,
            result.fail_reason
        )

    total_time = int((time.time() - t0) * 1000)

    # ── Step 4: Summary Report ──────────────────────────────
    print_header("Step 4: Execution Summary")

    passed = sum(1 for r in results if r.result == '通过')
    failed = sum(1 for r in results if r.result == '失败')
    errors = sum(1 for r in results if r.result == '错误')
    total_heals = sum(r.self_heal_events for r in results)

    pass_rate = passed / len(results) * 100 if results else 0

    print(f"""
  +---------------------------------------+
  |  Phase 0 Execution Report             |
  +---------------------------------------+
  |  Total cases:   {len(results):3d}                   |
  |  [PASS] Passed: {passed:3d}                   |
  |  [FAIL] Failed: {failed:3d}                   |
  |  [ERR]  Errors: {errors:3d}                   |
  |  Pass rate:     {pass_rate:.0f}%                  |
  |  Self-heals:    {total_heals:3d}                   |
  |  Total time:    {total_time}ms              |
  +---------------------------------------+
""")

    # Step-by-step details
    print("  Detailed step results:")
    for r in results:
        print(f"\n  [{r.case_id}] ({r.result})")
        for sr in r.step_results:
            icon = '+' if sr.result == '通过' else '-'
            print(f"      Step {sr.step}: {icon} {sr.result}  ({sr.duration_ms}ms)"
                  + (f" -- {sr.error}" if sr.error else ""))

    # ── Step 5: POKB Health ────────────────────────────────
    print_header("Step 5: POKB Health Status")
    for entry in pokb.list_all():
        status = '[OK]' if entry['validation_count'] > 0 else '[--]'
        print(f"  {status} {entry['element_name']:12s} "
              f"validated={entry['validation_count']} healed={entry['heal_count']}")

    pokb.close()

    # Exit code
    if passed == len(results):
        print("\n*** Phase 0 PASSED! All cases 100% success. ***\n")
        return 0
    else:
        print(f"\nWARNING: Phase 0 partially passed. Rate: {passed}/{len(results)}\n")
        return 1


if __name__ == '__main__':
    sys.exit(main())
