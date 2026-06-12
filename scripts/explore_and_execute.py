#!/usr/bin/env python
"""Explore IOT Device Page + Generate + Execute Real Cases."""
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


def extract_elements(page):
    js = """() => {
        const els = [];
        const seen = new Set();
        const sels = [
            'button', 'a[href]', 'input', 'select', 'textarea',
            '.ant-btn', '.ant-select', '.ant-input',
            '.ant-menu-item', '.ant-tabs-tab',
            '[role="button"]', '[data-testid]',
        ];
        for (const s of sels) {
            try {
                document.querySelectorAll(s).forEach(e => {
                    if (e.offsetParent === null && e.tagName !== 'BODY') return;
                    if (e.offsetWidth === 0 && e.offsetHeight === 0) return;
                    let name = e.getAttribute('aria-label')
                        || e.getAttribute('data-testid')
                        || e.placeholder
                        || (e.innerText && e.innerText.trim().length < 40 ? e.innerText.trim() : '')
                        || e.value
                        || e.name
                        || e.id || '';
                    if (name && !seen.has(name) && name.length > 0 && name.length < 50) {
                        seen.add(name);
                        els.push(name);
                    }
                });
            } catch(ex) {}
        }
        return els.slice(0, 40);
    }"""
    return page.evaluate(js)


def main():
    print("=" * 60)
    print("IOT Device Page: Explore + Execute")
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
    print(f"URL:  {page.url}")

    # Extract real elements
    elements = extract_elements(page)
    print(f"\nReal elements on page ({len(elements)}):")
    for i, e in enumerate(elements, 1):
        print(f"  {i:2d}. {e}")

    # Screenshot
    os.makedirs("data/test_screenshots", exist_ok=True)
    page.screenshot(path="data/test_screenshots/iot_page.png")

    # Now generate and execute cases based on REAL elements
    print(f"\n{'='*60}")
    print("Generating cases from REAL elements...")
    print(f"{'='*60}")

    from src.storage.case_store import CaseStore
    from src.storage.case_model import TestCase, TestStep

    db_path = str(PROJECT_ROOT / "data" / "platform.db")
    case_store = CaseStore(db_path=db_path)

    # Build cases from real elements
    real_cases = []

    # Case 1: Search functionality
    if any("搜索" in e for e in elements):
        case = TestCase(
            sub_function="搜索功能",
            test_item="在搜索框输入关键词，验证列表过滤",
            priority="P0",
            preconditions="已登录系统，已进入IOT设备列表页面",
            test_steps=[
                TestStep(step=1, action="找到搜索输入框", selector_hint="搜索框",
                         primary_selector="input[placeholder*='搜索'], input[placeholder*='search']",
                         element_type="input", action_type="fill", data="测试设备"),
                TestStep(step=2, action="等待列表刷新", action_type="wait"),
                TestStep(step=3, action="验证列表已过滤", selector_hint="列表",
                         primary_selector=".ant-table-tbody", element_type="table", action_type="assert"),
            ],
            expected_result="列表显示包含搜索关键词的设备",
            module_path="IOT设备",
            source_type="AI探索生成",
        )
        real_cases.append(case)
        print("  + 搜索过滤用例")

    # Case 2: Pagination
    if any("分页" in e or "pagination" in e.lower() for e in elements):
        case = TestCase(
            sub_function="分页功能",
            test_item="点击下一页，验证分页切换",
            priority="P1",
            preconditions="已登录系统，已进入IOT设备列表页面",
            test_steps=[
                TestStep(step=1, action="找到分页组件", selector_hint="分页",
                         primary_selector=".ant-pagination", element_type="pagination", action_type="assert"),
                TestStep(step=2, action="点击下一页按钮", selector_hint="下一页",
                         primary_selector=".ant-pagination-next", element_type="button", action_type="click"),
                TestStep(step=3, action="等待列表刷新", action_type="wait"),
                TestStep(step=4, action="验证页码变化", selector_hint="当前页",
                         primary_selector=".ant-pagination-item-active", element_type="page", action_type="assert"),
            ],
            expected_result="列表显示第二页数据，当前页码变为2",
            module_path="IOT设备",
            source_type="AI探索生成",
        )
        real_cases.append(case)
        print("  + 分页切换用例")

    # Case 3: Table view
    if any("table" in e.lower() or "列表" in e for e in elements):
        case = TestCase(
            sub_function="列表展示",
            test_item="验证设备列表正确显示数据",
            priority="P0",
            preconditions="已登录系统，已进入IOT设备列表页面",
            test_steps=[
                TestStep(step=1, action="等待表格加载", action_type="wait"),
                TestStep(step=2, action="验证表格有数据行", selector_hint="表格数据",
                         primary_selector=".ant-table-tbody tr", element_type="row", action_type="assert"),
                TestStep(step=3, action="验证表格有表头", selector_hint="表头",
                         primary_selector=".ant-table-thead", element_type="header", action_type="assert"),
            ],
            expected_result="表格显示设备数据，有表头和数据行",
            module_path="IOT设备",
            source_type="AI探索生成",
        )
        real_cases.append(case)
        print("  + 列表展示用例")

    # Case 4: Refresh
    case = TestCase(
        sub_function="刷新功能",
        test_item="点击刷新按钮，验证数据重新加载",
        priority="P2",
        preconditions="已登录系统，已进入IOT设备列表页面",
        test_steps=[
            TestStep(step=1, action="找到刷新按钮", selector_hint="刷新",
                     primary_selector="button:has-text('刷新'), .ant-btn:has-text('刷新')",
                     element_type="button", action_type="click"),
            TestStep(step=2, action="等待数据加载", action_type="wait"),
            TestStep(step=3, action="验证表格数据存在", selector_hint="表格",
                     primary_selector=".ant-table-tbody", element_type="table", action_type="assert"),
        ],
        expected_result="数据重新加载，表格显示最新数据",
        module_path="IOT设备",
        source_type="AI探索生成",
    )
    real_cases.append(case)
    print("  + 刷新功能用例")

    # Execute cases
    print(f"\n{'='*60}")
    print(f"Executing {len(real_cases)} cases...")
    print(f"{'='*60}")

    results = []
    for i, case in enumerate(real_cases, 1):
        print(f"\n[{i}/{len(real_cases)}] {case.test_item}")

        # Navigate to page
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

        result = {"case_id": f"REAL-{i:03d}", "test_item": case.test_item, "result": "pass", "steps": []}

        for step in case.test_steps:
            sn = step.step
            sel = step.primary_selector
            data = step.data
            atype = step.action_type

            print(f"  Step {sn}: {step.action[:40]}")

            try:
                if atype == 'fill' and sel:
                    page.fill(sel, data, timeout=5000)
                    print(f"    OK: filled")
                elif atype == 'click' and sel:
                    page.click(sel, timeout=5000)
                    print(f"    OK: clicked")
                elif atype == 'wait':
                    page.wait_for_timeout(2000)
                    print(f"    OK: waited")
                elif atype == 'assert' and sel:
                    page.wait_for_selector(sel, timeout=5000)
                    print(f"    OK: found")
                else:
                    print(f"    SKIP")
                    result["steps"].append({"step": sn, "result": "skip"})
                    continue

                result["steps"].append({"step": sn, "result": "pass"})

            except Exception as e:
                print(f"    FAIL: {str(e)[:50]}")
                result["steps"].append({"step": sn, "result": "fail"})
                result["result"] = "fail"

        results.append(result)
        tag = "PASS" if result["result"] == "pass" else "FAIL"
        print(f"  => {tag}")

    # Summary
    print(f"\n{'='*60}")
    print("FINAL RESULTS")
    print(f"{'='*60}")

    passed = sum(1 for r in results if r["result"] == "pass")
    failed = sum(1 for r in results if r["result"] == "fail")
    print(f"Total: {len(results)} | Passed: {passed} | Failed: {failed}")

    for r in results:
        tag = "PASS" if r["result"] == "pass" else "FAIL"
        print(f"  [{tag}] {r['test_item'][:50]}")

    browser.close()
    pw.stop()
    case_store.close()

    out = PROJECT_ROOT / "data" / "execution_results.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nResults -> {out}")


if __name__ == "__main__":
    main()
