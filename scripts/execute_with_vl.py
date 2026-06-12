#!/usr/bin/env python
"""Execute with VL Model — AI understands page visually, no CSS selectors.

Usage:
    python scripts/execute_with_vl.py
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


def call_vl_model(screenshot_base64, prompt):
    """Call VL model with screenshot + prompt."""
    api_key = os.getenv("MIDSCENE_MODEL_API_KEY", "")
    base_url = os.getenv("MIDSCENE_MODEL_BASE_URL", "https://ark.cn-beijing.volces.com/api/coding/v3")
    model = os.getenv("MIDSCENE_MODEL_NAME", "doubao-seed-2.0-pro")

    if not api_key:
        return "No API key"

    payload = {
        "model": model,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{screenshot_base64}"}},
                {"type": "text", "text": prompt}
            ]
        }],
        "max_tokens": 512,
        "temperature": 0.1,
    }

    req = url_request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        method="POST",
    )

    with url_request.urlopen(req, timeout=30) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        return body["choices"][0]["message"]["content"]


def take_screenshot_b64(page):
    """Take screenshot and return base64."""
    screenshot = page.screenshot()
    return base64.b64encode(screenshot).decode("utf-8")


def main():
    print("=" * 60)
    print("VL Model Based Test Execution")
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
                try:
                    auth_path.write_text(
                        json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding="utf-8")
                except:
                    pass
                break
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    print(f"Page: {page.title()}")

    # VL-based test cases
    test_cases = [
        {
            "name": "页面包含设备列表表格",
            "action": "assert",
            "prompt": "请判断这个页面是否包含一个设备列表表格？回答 true 或 false。",
        },
        {
            "name": "页面有搜索框",
            "action": "assert",
            "prompt": "请判断这个页面是否有搜索输入框？回答 true 或 false。",
        },
        {
            "name": "点击第一个设备查看详情",
            "action": "click",
            "prompt": "请找到页面中设备列表的第一行数据，告诉我它的位置坐标（x, y 格式）。如果找不到，回答 none。",
        },
    ]

    results = []
    for i, tc in enumerate(test_cases, 1):
        print(f"\n[{i}/{len(test_cases)}] {tc['name']}")

        # Take screenshot
        screenshot_b64 = take_screenshot_b64(page)

        # Call VL model
        try:
            response = call_vl_model(screenshot_b64, tc["prompt"])
            print(f"  VL Response: {response[:100]}")

            if tc["action"] == "assert":
                passed = "true" in response.lower()
                result = {"test": tc["name"], "result": "pass" if passed else "fail", "response": response}
                print(f"  => {'PASS' if passed else 'FAIL'}")

            elif tc["action"] == "click":
                # Parse coordinates from response (handle <point>x y</point> format)
                import re
                coord_match = re.search(r'<point>\s*(\d+)\s+(\d+)\s*</point>', response)
                if not coord_match:
                    coord_match = re.search(r'(\d+)\s*[,，]\s*(\d+)', response)
                if coord_match:
                    x, y = int(coord_match.group(1)), int(coord_match.group(2))
                    page.mouse.click(x, y)
                    page.wait_for_timeout(2000)
                    result = {"test": tc["name"], "result": "pass", "response": response}
                    print(f"  => Clicked at ({x}, {y})")
                else:
                    result = {"test": tc["name"], "result": "fail", "response": response}
                    print(f"  => No coordinates found")

            results.append(result)

        except Exception as e:
            print(f"  ERROR: {e}")
            results.append({"test": tc["name"], "result": "error", "response": str(e)})

    # Summary
    print(f"\n{'='*60}")
    print("VL Execution Results")
    print(f"{'='*60}")

    passed = sum(1 for r in results if r["result"] == "pass")
    total = len(results)
    print(f"Passed: {passed}/{total}")

    for r in results:
        tag = "PASS" if r["result"] == "pass" else "FAIL"
        print(f"  [{tag}] {r['test']}")

    browser.close()
    pw.stop()


if __name__ == "__main__":
    main()
