#!/usr/bin/env python
"""Batch Import Test Points — Convert exploration reports to formal test cases.

Usage:
    python scripts/import_test_points.py

This script:
1. Clears all existing functional test cases
2. Reads exploration reports from database
3. Converts test points to formal test cases
4. Inserts them into CaseStore
"""
import os
import sys
import json
from pathlib import Path

# Ensure project root is on path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load environment variables
from dotenv import load_dotenv
load_dotenv(override=True)


def main():
    print("=" * 60)
    print("Import Test Points to Case Store")
    print("=" * 60)

    from src.storage.exploration_store import ExplorationStore
    from src.storage.case_store import CaseStore
    from src.storage.case_model import TestCase, TestStep

    # Initialize stores
    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    exploration_db_path = str(PROJECT_ROOT / "data" / "agent_e2e_test.db")
    
    # Use agent_e2e_test.db for exploration reports (where they were stored)
    if os.path.exists(exploration_db_path):
        exploration_store = ExplorationStore(db_path=exploration_db_path)
        print(f"  Using exploration DB: {exploration_db_path}")
    else:
        exploration_store = ExplorationStore(db_path=db_path)
        print(f"  Using main DB: {db_path}")
    
    case_store = CaseStore(db_path=db_path)

    # Step 1: Clear existing test cases
    print("\n[Step 1] Clearing existing test cases...")
    existing_cases = case_store.list_all(limit=10000)
    print(f"  Found {len(existing_cases)} existing cases")

    if existing_cases:
        # Soft-delete all cases
        for case in existing_cases:
            case.status = "废弃"
            case_store.update(case)
        print(f"  Marked {len(existing_cases)} cases as deprecated")

    # Step 2: Load exploration reports
    print("\n[Step 2] Loading exploration reports...")
    reports = exploration_store.list_recent(limit=100)
    print(f"  Found {len(reports)} reports")

    # Step 3: Convert test points to cases
    print("\n[Step 3] Converting test points to cases...")
    total_imported = 0
    total_test_points = 0

    for report in reports:
        try:
            test_points = json.loads(report.get("test_points", "[]"))
            if not test_points:
                continue

            module_name = report.get("module_name", "未知模块")
            print(f"\n  Module: {module_name} ({len(test_points)} test points)")

            for tp in test_points:
                # Create TestCase from test point
                case = _create_case_from_test_point(tp, module_name)
                case_store.insert(case)
                total_imported += 1

            total_test_points += len(test_points)

        except Exception as e:
            print(f"  Error processing report: {e}")
            continue

    # Step 4: Summary
    print("\n" + "=" * 60)
    print("Import Summary")
    print("=" * 60)
    print(f"  Reports processed: {len(reports)}")
    print(f"  Test points found: {total_test_points}")
    print(f"  Cases imported: {total_imported}")

    # Verify
    final_cases = case_store.list_all(limit=10000)
    print(f"  Total cases in store: {len(final_cases)}")

    # Show sample
    if final_cases:
        print(f"\n  Sample cases:")
        for case in final_cases[:5]:
            print(f"    - [{case.priority}] {case.test_item}")

    # Cleanup
    exploration_store.close()
    case_store.close()

    print(f"\n{'='*60}")
    print("Import Complete!")
    print(f"{'='*60}")


def _create_case_from_test_point(tp: dict, module_name: str):
    """Create a TestCase from a test point dictionary.

    Args:
        tp: Test point dict from exploration report
        module_name: Module name

    Returns:
        TestCase instance
    """
    from src.storage.case_model import TestCase, TestStep

    # Build test steps from test point
    steps = [
        TestStep(
            step=1,
            action=tp.get("description", ""),
            data="",
            expected=tp.get("expected_behavior", ""),
            selector_hint="",
            primary_selector="",
            fallback_selectors="",
            element_type="",
            action_type="",
        )
    ]

    # Create TestCase
    case = TestCase(
        sub_function=tp.get("target", ""),
        test_item=tp.get("description", ""),
        priority=tp.get("priority_hint", "P2"),
        preconditions=f"已登录系统，已进入{module_name}页面",
        test_steps=steps,
        expected_result=tp.get("expected_behavior", ""),
        module_path=module_name,
        case_type="功能测试",
        source_type="AI探索生成",
        review_status="待评审",
        scenario_type=tp.get("scenario_type", ""),
        remark=f"Test Point: {tp.get('id', '')} | Dimension: {tp.get('dimension', '')}",
    )

    return case


if __name__ == "__main__":
    main()
