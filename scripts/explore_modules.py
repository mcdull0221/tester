#!/usr/bin/env python
"""Multi-Module Exploration Script — Explore TianXuan SPA pages.

Usage:
    python scripts/explore_modules.py

This script explores multiple modules on TianXuan SPA and generates
a comprehensive exploration report with test points.
"""
import os
import sys
import json
import time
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


# Key pages to explore across modules
EXPLORE_TARGETS = [
    {
        "module": "设备中心",
        "pages": [
            {"name": "设备列表", "url": "https://app.example.com/#/device/list/iot"},
            {"name": "设备监控", "url": "https://app.example.com/#/device/monitor/cabinet"},
        ]
    },
    {
        "module": "订单中心",
        "pages": [
            {"name": "订单列表", "url": "https://app.example.com/#/trade/order/list"},
        ]
    },
    {
        "module": "运营中心",
        "pages": [
            {"name": "网点列表", "url": "https://app.example.com/#/operate/spot/spotManage"},
        ]
    },
    {
        "module": "用户中心",
        "pages": [
            {"name": "用户列表", "url": "https://app.example.com/#/user/list"},
        ]
    },
]


def main():
    print("=" * 60)
    print("TianXuan Multi-Module Exploration")
    print("=" * 60)

    from src.storage.exploration_store import ExplorationStore
    from src.storage.assertion_store import AssertionStore
    from src.storage.learning_store import LearningStore
    from src.agents.test_agent import TestAgent
    from src.ai.llm_client import LLMClient
    from unittest.mock import MagicMock

    # Initialize
    db_path = str(PROJECT_ROOT / "data" / "agent_e2e_test.db")
    exploration_store = ExplorationStore(db_path=db_path)
    assertion_store = AssertionStore(db_path=db_path)
    learning_store = LearningStore(db_path=db_path)

    agent = TestAgent(
        case_store=MagicMock(),
        pokb=MagicMock(),
        rag_engine=MagicMock(),
        execution_store=MagicMock(),
        exploration_store=exploration_store,
        assertion_store=assertion_store,
        learning_store=learning_store,
    )

    llm = LLMClient()
    print(f"LLM Provider: {llm._provider}")

    # Exploration results
    all_results = []

    for target in EXPLORE_TARGETS:
        module = target["module"]
        print(f"\n{'='*60}")
        print(f"Module: {module}")
        print(f"{'='*60}")

        for page_info in target["pages"]:
            page_name = page_info["name"]
            url = page_info["url"]

            print(f"\nExploring: {page_name}")
            print(f"  URL: {url}")

            try:
                result = agent.execute_mode(
                    "explore",
                    url=url,
                    module_name=module,
                    max_depth=1,
                )

                print(f"  Elements: {len(result.get('page_graph', {}).get(url, []))}")
                print(f"  Test Points: {len(result.get('test_points', []))}")
                print(f"  Suggested Cases: {len(result.get('suggested_cases', []))}")

                all_results.append({
                    "module": module,
                    "page": page_name,
                    "url": url,
                    "report_id": result.get("report_id"),
                    "test_points_count": len(result.get("test_points", [])),
                    "cases_count": len(result.get("suggested_cases", [])),
                })

            except Exception as e:
                print(f"  Error: {e}")
                all_results.append({
                    "module": module,
                    "page": page_name,
                    "url": url,
                    "error": str(e),
                })

            # Brief pause between explorations
            time.sleep(2)

    # Summary
    print(f"\n{'='*60}")
    print("Exploration Summary")
    print(f"{'='*60}")

    total_pages = len(all_results)
    total_test_points = sum(r.get("test_points_count", 0) for r in all_results)
    total_cases = sum(r.get("cases_count", 0) for r in all_results)
    successful = sum(1 for r in all_results if "error" not in r)

    print(f"Pages explored: {successful}/{total_pages}")
    print(f"Total test points: {total_test_points}")
    print(f"Total suggested cases: {total_cases}")

    # Save summary
    summary_path = PROJECT_ROOT / "data" / "exploration_summary.json"
    with open(summary_path, 'w', encoding='utf-8') as f:
        json.dump({
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "results": all_results,
            "summary": {
                "total_pages": total_pages,
                "successful": successful,
                "total_test_points": total_test_points,
                "total_cases": total_cases,
            }
        }, f, ensure_ascii=False, indent=2)

    print(f"\nSummary saved: {summary_path}")

    # Cleanup
    exploration_store.close()
    assertion_store.close()
    learning_store.close()

    print(f"\n{'='*60}")
    print("Exploration Complete!")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
