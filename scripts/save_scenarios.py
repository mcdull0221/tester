#!/usr/bin/env python
"""Save exploration scenarios to CaseStore."""
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(override=True)


def main():
    print("=" * 60)
    print("Save Exploration Scenarios to CaseStore")
    print("=" * 60)

    # Load exploration results
    results_path = PROJECT_ROOT / "data" / "exploration_test_result.json"
    if not results_path.exists():
        print("No exploration results found. Run test_real_exploration.py first.")
        return

    data = json.loads(results_path.read_text(encoding='utf-8'))
    scenarios = data.get("scenarios", [])
    module_name = data.get("module_name", "未知模块")

    if not scenarios:
        print("No scenarios found in exploration results.")
        return

    print(f"\nFound {len(scenarios)} scenarios to save")

    # Initialize store
    from src.storage.case_store import CaseStore
    from src.storage.case_model import TestCase, TestStep

    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)

    saved_ids = []
    for i, scenario in enumerate(scenarios, 1):
        name = scenario.get("name", f"场景{i}")
        priority = scenario.get("priority", "P1")
        steps_data = scenario.get("steps", [])
        description = scenario.get("description", "")

        print(f"\n[{i}/{len(scenarios)}] {name}")
        print(f"  Priority: {priority}")
        print(f"  Steps: {len(steps_data)}")

        # Build test steps
        steps = []
        for s in steps_data:
            steps.append(TestStep(
                step=s.get("step", 1),
                action=s.get("action", ""),
                action_type=s.get("action_type", ""),
                data=s.get("data", ""),
                expected=s.get("expected", ""),
            ))

        # Create TestCase
        case = TestCase(
            sub_function=name,
            test_item=description or name,
            priority=priority,
            preconditions=f"已登录系统，已进入{module_name}页面",
            test_steps=steps,
            expected_result=steps[-1].expected if steps else "",
            module_path=module_name,
            case_type="功能测试",
            source_type="AI探索生成",
            review_status="待评审",
            scenario_type="scenario",
            remark=f"Generated from exploration of {data.get('url', '')}",
        )

        # Save
        case_id = case_store.insert(case)
        saved_ids.append(case_id)
        print(f"  Saved: {case_id}")

    # Summary
    print(f"\n{'='*60}")
    print(f"Saved {len(saved_ids)} scenarios to CaseStore")
    print(f"Module: {module_name}")
    print(f"Case IDs: {', '.join(saved_ids)}")
    print(f"{'='*60}")

    case_store.close()


if __name__ == "__main__":
    main()
