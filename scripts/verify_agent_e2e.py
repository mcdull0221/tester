#!/usr/bin/env python
"""E2E Verification Script — AI Test Agent on TianXuan SPA.

Usage:
    python scripts/verify_agent_e2e.py

This script:
1. Launches a visible browser for manual login
2. Waits for user to complete login
3. Runs ExplorerHandler on TianXuan device center page
4. Verifies real Playwright integration works
"""
import os
import sys
import json
import time
import tempfile
from pathlib import Path

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load environment variables
from dotenv import load_dotenv
load_dotenv(override=True)

# Windows ProactorEventLoop fix
if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())


def main():
    print("=" * 60)
    print("AI Test Agent — E2E Verification on TianXuan SPA")
    print("=" * 60)

    # Step 1: Launch browser for manual login
    print("\n[Step 1] Launching browser for manual login...")
    from playwright.sync_api import sync_playwright

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    context = browser.new_context(viewport={"width": 1920, "height": 1080})
    page = context.new_page()

    # Navigate to TianXuan login page
    login_url = "https://app.example.com/#/auth/login"
    print(f"  Navigating to: {login_url}")
    page.goto(login_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(2000)

    print("\n  >>> Please complete login in the browser <<<")
    print("  >>> You have 60 seconds... <<<")

    # Wait for user to login (check URL change)
    start_time = time.time()
    logged_in = False
    while time.time() - start_time < 60:
        current_url = page.url
        if '/auth/login' not in current_url and '/auth/qrcode-login' not in current_url:
            logged_in = True
            print(f"\n  Login detected! Current URL: {current_url[:80]}")
            break
        time.sleep(2)

    if not logged_in:
        print("\n  Login timeout — proceeding anyway (may fail)")

    # Save auth state
    auth_dir = PROJECT_ROOT / "data"
    auth_dir.mkdir(exist_ok=True)
    auth_path = auth_dir / "auth_state.json"

    storage_state = context.storage_state()
    auth_path.write_text(
        json.dumps(storage_state, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )
    print(f"  Auth state saved: {auth_path}")

    # Close the login browser
    browser.close()
    pw.stop()

    # Step 2: Run ExplorerHandler with real Playwright
    print("\n[Step 2] Running ExplorerHandler with real Playwright...")

    from src.storage.exploration_store import ExplorationStore
    from src.storage.assertion_store import AssertionStore
    from src.storage.learning_store import LearningStore
    from src.drivers.pokb import PageObjectKB
    from src.agents.test_agent import TestAgent
    from unittest.mock import MagicMock

    # Create temp database
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")

        # Initialize stores
        exploration_store = ExplorationStore(db_path=db_path)
        assertion_store = AssertionStore(db_path=db_path)
        learning_store = LearningStore(db_path=db_path)

        # Initialize TestAgent
        agent = TestAgent(
            case_store=MagicMock(),
            pokb=MagicMock(),
            rag_engine=MagicMock(),
            execution_store=MagicMock(),
            exploration_store=exploration_store,
            assertion_store=assertion_store,
            learning_store=learning_store,
        )

        # Run exploration on TianXuan device center
        target_url = "https://app.example.com/#/device"
        module_name = "设备中心"

        print(f"  Target: {target_url}")
        print(f"  Module: {module_name}")

        result = agent.execute_mode(
            "explore",
            url=target_url,
            module_name=module_name,
            max_depth=1,
        )

        # Step 3: Display results
        print("\n[Step 3] Exploration Results:")
        print("-" * 40)
        print(f"  Report ID: {result['report_id']}")
        print(f"  Module: {result['module_name']}")
        print(f"  URL: {result['url']}")
        print(f"  Pages visited: {result['pages_visited']}")
        print(f"  Test points: {len(result['test_points'])}")
        print(f"  Suggested cases: {len(result['suggested_cases'])}")
        print(f"  POKB updates: {len(result['pokb_updates'])}")

        if result.get('page_graph'):
            print(f"\n  Page graph:")
            for source, targets in result['page_graph'].items():
                for t in targets:
                    print(f"    {source} → {t['target']} ({t['action']})")

        if result.get('pokb_updates'):
            print(f"\n  POKB updates needed:")
            for update in result['pokb_updates'][:5]:
                print(f"    - {update['action']}: {update['element_name']}")

        # Verify report was saved
        report = exploration_store.get(result['report_id'])
        if report:
            print(f"\n  Report verified in database: ✅")
        else:
            print(f"\n  Report NOT found in database: ❌")

        # Cleanup
        exploration_store.close()
        assertion_store.close()
        learning_store.close()

    print("\n" + "=" * 60)
    print("E2E Verification Complete!")
    print("=" * 60)


if __name__ == "__main__":
    main()
