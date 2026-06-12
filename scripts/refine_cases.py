#!/usr/bin/env python
"""Refine Test Cases — Use LLM to expand simple test points into executable steps.

Usage:
    python scripts/refine_cases.py --module 订单中心
"""
import os
import sys
import json
import argparse
import yaml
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
    parser = argparse.ArgumentParser(description="Refine test cases with LLM")
    parser.add_argument("--module", "-m", required=True, help="Module name to refine")
    parser.add_argument("--limit", "-l", type=int, default=20, help="Max cases to refine")
    args = parser.parse_args()

    print("=" * 60)
    print(f"Refine Test Cases: {args.module}")
    print("=" * 60)

    from src.storage.case_store import CaseStore
    from src.ai.llm_client import LLMClient
    from src.storage.case_model import TestCase, TestStep

    # Initialize
    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)
    llm = LLMClient()

    print(f"LLM Provider: {llm._provider}")

    # Load cases
    cases = case_store.get_by_module(args.module)
    print(f"Found {len(cases)} cases")

    if not cases:
        print("No cases to refine")
        return

    # Load refinement prompt template
    template_path = PROJECT_ROOT / "prompts" / "case_refinement.yaml"
    if template_path.exists():
        with open(template_path, 'r', encoding='utf-8') as f:
            template = yaml.safe_load(f)
    else:
        template = _get_default_template()

    system = template.get("system", "")
    user_template = template.get("user_prompt_template", "")

    # Refine each case
    refined_count = 0
    for i, case in enumerate(cases[:args.limit], 1):
        print(f"\n[{i}/{min(len(cases), args.limit)}] Refining: {case.test_item}")

        # Build prompt
        user_prompt = user_template.format(
            test_item=case.test_item,
            preconditions=case.preconditions,
            expected_result=case.expected_result,
            module=case.module_path,
            scenario_type=case.scenario_type or "功能测试",
        )

        # Call LLM
        try:
            response = llm.chat(
                system=system,
                user=user_prompt,
                temperature=0.3,
                max_tokens=4096,
            )

            # Parse response
            refined = _parse_llm_response(response)

            if refined and refined.get("test_steps"):
                # Update case with refined steps
                steps = []
                for s in refined["test_steps"]:
                    steps.append(TestStep(
                        step=s.get("step", 1),
                        action=s.get("action", ""),
                        data=s.get("data", ""),
                        expected=s.get("expected", ""),
                        selector_hint=s.get("selector_hint", ""),
                        primary_selector=s.get("primary_selector", ""),
                        fallback_selectors=json.dumps(s.get("fallback_selectors", [])),
                        element_type=s.get("element_type", ""),
                        action_type=s.get("action_type", ""),
                    ))

                case.test_steps = steps
                if refined.get("preconditions"):
                    case.preconditions = refined["preconditions"]
                if refined.get("expected_result"):
                    case.expected_result = refined["expected_result"]

                case_store.update(case)
                refined_count += 1
                print(f"  OK: {len(steps)} steps")
            else:
                print(f"  SKIP: No steps in response")

        except Exception as e:
            print(f"  ERROR: {e}")
            continue

    # Summary
    print("\n" + "=" * 60)
    print("Refinement Summary")
    print("=" * 60)
    print(f"Cases refined: {refined_count}/{min(len(cases), args.limit)}")

    # Cleanup
    case_store.close()

    print(f"\n{'='*60}")
    print("Refinement Complete!")
    print(f"{'='*60}")


def _get_default_template():
    """Get default refinement prompt template."""
    return {
        "system": """你是一位资深的测试工程师，负责将简单的测试点扩展为可执行的测试用例。

你需要为每个测试点生成详细的测试步骤，包括：
1. 具体的操作步骤（点击、输入、等待等）
2. 每步的测试数据
3. 每步的预期结果
4. 元素选择器提示（用于自动化定位）
5. 操作类型（click, fill, navigate, wait, assert）

测试步骤要求：
- 每个步骤只做一件事
- 步骤描述要具体可执行
- 包含必要的测试数据
- 预期结果要可验证

输出格式为 JSON：
{
    "preconditions": "详细的前置条件",
    "expected_result": "详细的预期结果",
    "test_steps": [
        {
            "step": 1,
            "action": "具体操作描述",
            "data": "测试数据",
            "expected": "预期结果",
            "selector_hint": "元素名称",
            "primary_selector": "CSS选择器",
            "fallback_selectors": ["备选选择器"],
            "element_type": "button|input|select|link",
            "action_type": "click|fill|navigate|wait|assert"
        }
    ]
}""",
        "user_prompt_template": """请为以下测试用例生成详细的测试步骤：

## 测试用例
- 测试项: {test_item}
- 前置条件: {preconditions}
- 预期结果: {expected_result}
- 所属模块: {module}
- 测试类型: {scenario_type}

## 要求
1. 将测试项扩展为3-8个具体操作步骤
2. 每步包含：操作描述、测试数据、预期结果、元素选择器
3. 选择器优先使用：[data-testid] > [aria-label] > button:has-text() > input[name]
4. 操作类型：click（点击）、fill（输入）、navigate（导航）、wait（等待）、assert（断言）

请输出 JSON 格式的详细测试步骤。"""
}


def _parse_llm_response(response: str) -> dict:
    """Parse LLM JSON response."""
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        pass

    # Try extracting from code block
    import re
    code_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', response, re.DOTALL)
    if code_match:
        try:
            return json.loads(code_match.group(1))
        except json.JSONDecodeError:
            pass

    # Try finding JSON object
    json_match = re.search(r'\{[\s\S]*\}', response)
    if json_match:
        try:
            return json.loads(json_match.group(0))
        except json.JSONDecodeError:
            pass

    return {}


if __name__ == "__main__":
    main()
