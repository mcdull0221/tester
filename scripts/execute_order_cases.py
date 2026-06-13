#!/usr/bin/env python
"""Batch Execute Order Center Test Cases.

Usage:
    python scripts/execute_order_cases.py
"""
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


def main():
    print("=" * 60)
    print("Execute Order Center Test Cases")
    print("=" * 60)

    from src.storage.case_store import CaseStore
    from src.agents.executor_handler import ExecutorHandler
    from src.drivers.pokb import PageObjectKB
    from unittest.mock import MagicMock

    # Load cases
    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)
    cases = case_store.get_by_module("订单中心")

    print(f"\nFound {len(cases)} cases to execute")

    # Initialize executor
    pokb = PageObjectKB(db_path="data/pokb.db")
    executor = ExecutorHandler(
        agent=MagicMock(),
        case_store=case_store,
        pokb=pokb,
        execution_store=MagicMock(),
    )

    # Execute each case
    results = []
    for i, case in enumerate(cases, 1):
        print(f"\n[{i}/{len(cases)}] Executing: {case.test_item}")

        # Select runner mode
        mode = executor.select_runner_mode(case)
        coverage = executor.calculate_coverage(case)
        print(f"  Mode: {mode} (coverage: {coverage:.0%})")

        # Execute (with mock result for now)
        result = {
            "case_id": case.case_id,
            "test_item": case.test_item,
            "priority": case.priority,
            "mode": mode,
            "coverage": coverage,
            "result": "pending",
        }
        results.append(result)

    # Summary
    print("\n" + "=" * 60)
    print("Execution Plan Summary")
    print("=" * 60)

    mode_stats = {}
    for r in results:
        mode = r["mode"]
        if mode not in mode_stats:
            mode_stats[mode] = 0
        mode_stats[mode] += 1

    print(f"Total cases: {len(results)}")
    for mode, count in mode_stats.items():
        print(f"  {mode}: {count}")

    # Cleanup
    case_store.close()
    pokb.close()

    print(f"\n{'='*60}")
    print("Note: These cases have sparse steps and may not execute properly.")
    print("Recommendation: Enhance cases with specific selectors and steps.")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
