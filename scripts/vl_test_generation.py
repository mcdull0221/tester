#!/usr/bin/env python
"""VL-Guided Test Generation — AI sees page, generates accurate cases.

Flow:
1. Screenshot page
2. VL describes what it sees (elements, layout, functions)
3. LLM generates test cases based on VL description
4. Execute cases with VL assistance
"""
import os
import sys
import json
import time
import base64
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
from urllib import request as url_request

TARGET_URL = "https://app.example.com/#/device/list/iot"


def call_vl(screenshot_b64, prompt, max_tokens=1024, retries=2):
    """Call VL model with retry."""
    for attempt in range(retries + 1):
        try:
            api_key = os.getenv("MIDSCENE_MODEL_API_KEY", "")
            base_url = os.getenv("MIDSCENE_MODEL_BASE_URL",
                                 "https://ark.cn-beijing.volces.com/api/coding/v3")
            model = os.getenv("MIDSCENE_MODEL_NAME", "doubao-seed-2.0-pro")

            if not api_key:
                return "No API key"

            payload = {
                "model": model,
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_b64}"}},
                        {"type": "text", "text": prompt}
                    ]
                }],
                "max_tokens": max_tokens,
                "temperature": 0.1,
            }

            req = url_request.Request(
                f"{base_url}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {api_key}"},
                method="POST",
            )

            with url_request.urlopen(req, timeout=120) as resp:
                body = json.loads(resp.read().decode("utf-8"))
                return body["choices"][0]["message"]["content"]

        except Exception as e:
            if attempt < retries:
                print(f"    Retry {attempt + 1}...")
                time.sleep(2)
            else:
                raise e


def call_llm(system, user):
    """Call LLM for text generation."""
    from src.ai.llm_client import LLMClient
    llm = LLMClient()
    return llm.chat(system=system, user=user, temperature=0.3, max_tokens=4096)


def take_screenshot_b64(page):
    """Take screenshot and return base64."""
    return base64.b64encode(page.screenshot()).decode("utf-8")


def main():
    print("=" * 60)
    print("VL-Guided Test Generation")
    print("=" * 60)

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

    # Navigate
    print(f"\nOpening: {TARGET_URL}")
    page.goto(TARGET_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Check login
    if '/auth/login' in page.url:
        print("\n>>> Please LOGIN <<<")
        for _ in range(45):
            time.sleep(2)
            if '/auth/login' not in page.url:
                print("Login OK!")
                break
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    print(f"Page: {page.title()}")

    # Step 1: VL describes the page
    print(f"\n{'='*60}")
    print("Step 1: VL describes the page")
    print(f"{'='*60}")

    screenshot_b64 = take_screenshot_b64(page)
    page.screenshot(path="data/test_screenshots/vl_page.png")

    vl_prompt = """请详细描述这个页面的内容，包括：
1. 页面标题和主要功能
2. 所有可见的按钮（名称、位置）
3. 所有输入框（placeholder、位置）
4. 表格/列表内容（列名、数据行数）
5. 导航菜单
6. 其他交互元素

请用结构化格式输出。"""

    vl_description = call_vl(screenshot_b64, vl_prompt)
    print(f"\nVL Description:\n{vl_description[:500]}...")

    # Step 2: LLM generates test cases based on VL description
    print(f"\n{'='*60}")
    print("Step 2: LLM generates test cases")
    print(f"{'='*60}")

    llm_system = """你是一位资深测试工程师。根据页面描述生成可执行的测试用例。

输出 JSON 格式：
{
    "page_name": "页面名称",
    "test_cases": [
        {
            "name": "测试用例名称",
            "priority": "P0/P1/P2",
            "steps": [
                {
                    "action": "具体操作描述",
                    "action_type": "click/fill/navigate/wait/assert",
                    "target": "目标元素描述",
                    "data": "测试数据（如有）",
                    "expected": "预期结果"
                }
            ]
        }
    ]
}

要求：
1. 每个用例 3-6 个步骤
2. 操作描述要具体（如"点击搜索框"而不是"操作搜索"）
3. 包含断言验证步骤"""

    llm_user = f"""基于以下页面描述，生成 3-5 个测试用例：

{vl_description}

页面 URL: {page.url}
页面标题: {page.title()}"""

    llm_response = call_llm(llm_system, llm_user)

    # Parse LLM response
    try:
        test_plan = json.loads(llm_response)
    except:
        # Try extracting JSON from response
        import re
        match = re.search(r'\{[\s\S]*\}', llm_response)
        if match:
            test_plan = json.loads(match.group(0))
        else:
            print("Failed to parse LLM response")
            test_plan = {"test_cases": []}

    cases = test_plan.get("test_cases", [])
    print(f"\nGenerated {len(cases)} test cases:")
    for i, c in enumerate(cases, 1):
        print(f"  {i}. [{c.get('priority', 'P2')}] {c.get('name', '')}")
        for s in c.get("steps", []):
            print(f"     - {s.get('action', '')}")

    # Step 3: Execute cases with VL assistance
    print(f"\n{'='*60}")
    print("Step 3: Execute cases with VL")
    print(f"{'='*60}")

    results = []
    for i, case in enumerate(cases, 1):
        print(f"\n[{i}/{len(cases)}] {case.get('name', '')}")

        # Navigate back to page
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

        case_result = {"name": case.get("name", ""), "result": "pass", "steps": []}

        for step in case.get("steps", []):
            action = step.get("action", "")
            action_type = step.get("action_type", "")
            target = step.get("target", "")
            data = step.get("data", "")

            print(f"  {action[:50]}")

            try:
                if action_type == "click":
                    # Use VL to find element
                    ss = take_screenshot_b64(page)
                    vl_resp = call_vl(ss, f"请找到'{target or action}'的位置，返回坐标：<point>x y</point>。找不到回答 none。", max_tokens=128)

                    import re
                    coord_match = re.search(r'<point>\s*(\d+)\s+(\d+)\s*</point>', vl_resp)
                    if coord_match:
                        x, y = int(coord_match.group(1)), int(coord_match.group(2))
                        page.mouse.click(x, y)
                        page.wait_for_timeout(1000)
                        print(f"    OK: clicked ({x},{y})")
                        case_result["steps"].append({"action": action, "result": "pass"})
                    else:
                        print(f"    FAIL: no coordinates")
                        case_result["steps"].append({"action": action, "result": "fail"})
                        case_result["result"] = "fail"

                elif action_type == "fill":
                    # Use VL to find input
                    ss = take_screenshot_b64(page)
                    vl_resp = call_vl(ss, f"请找到'{target or action}'输入框的位置，返回坐标：<point>x y</point>。找不到回答 none。", max_tokens=128)

                    coord_match = re.search(r'<point>\s*(\d+)\s+(\d+)\s*</point>', vl_resp)
                    if coord_match:
                        x, y = int(coord_match.group(1)), int(coord_match.group(2))
                        page.mouse.click(x, y)
                        page.keyboard.type(data or "test")
                        print(f"    OK: filled at ({x},{y})")
                        case_result["steps"].append({"action": action, "result": "pass"})
                    else:
                        print(f"    FAIL: no coordinates")
                        case_result["steps"].append({"action": action, "result": "fail"})
                        case_result["result"] = "fail"

                elif action_type == "assert":
                    ss = take_screenshot_b64(page)
                    vl_resp = call_vl(ss, f"请判断页面是否满足：{action}。回答 true 或 false。", max_tokens=128)

                    passed = "true" in vl_resp.lower()
                    print(f"    {'OK' if passed else 'FAIL'}: {vl_resp[:30]}")
                    case_result["steps"].append({"action": action, "result": "pass" if passed else "fail"})
                    if not passed:
                        case_result["result"] = "fail"

                elif action_type == "wait":
                    page.wait_for_timeout(2000)
                    print(f"    OK: waited")
                    case_result["steps"].append({"action": action, "result": "pass"})

                else:
                    print(f"    SKIP: unknown type")
                    case_result["steps"].append({"action": action, "result": "skip"})

            except Exception as e:
                print(f"    ERROR: {str(e)[:50]}")
                case_result["steps"].append({"action": action, "result": "error"})
                case_result["result"] = "fail"

        results.append(case_result)
        tag = "PASS" if case_result["result"] == "pass" else "FAIL"
        print(f"  => {tag}")

    # Summary
    print(f"\n{'='*60}")
    print("FINAL RESULTS")
    print(f"{'='*60}")

    passed = sum(1 for r in results if r["result"] == "pass")
    total = len(results)
    print(f"Total: {total} | Passed: {passed} | Failed: {total - passed}")

    for r in results:
        tag = "PASS" if r["result"] == "pass" else "FAIL"
        print(f"  [{tag}] {r['name']}")

    # Save results
    out = PROJECT_ROOT / "data" / "vl_test_results.json"
    out.write_text(json.dumps({
        "page": TARGET_URL,
        "vl_description": vl_description,
        "test_cases": cases,
        "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResults -> {out}")

    browser.close()
    pw.stop()


if __name__ == "__main__":
    main()
