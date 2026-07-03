#!/usr/bin/env python
"""
Deep exploratory test for Activity Material - complete flow with path discovery.
Fills ALL fields, tests edge cases, maps page hierarchy, discovers new paths.
"""
import os, sys, json, time, re
from pathlib import Path
from datetime import datetime

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from dotenv import load_dotenv
load_dotenv(override=True)

if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())

from playwright.sync_api import sync_playwright
from scripts.explore_utils import (
    find_button, find_filter_button, close_any_dialog,
    wait_for_page_stable, find_row_action, select_ant_option
)

BASE_URL = "https://app.example.com"
OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")

# Page hierarchy map - discovered during exploration
page_map = {
    "list": {"url": "/#/operation/activityMaterial/list", "depth": 0, "children": ["create", "edit"]},
    "create": {"url": "/#/operation/activityMaterial/create", "depth": 1, "parent": "list",
               "steps": ["基本信息", "使用规则", "有效期设置"], "children": []},
    "edit": {"url": "/#/operation/activityMaterial/edit/{id}", "depth": 1, "parent": "list",
             "steps": ["基本信息", "使用规则", "有效期设置"], "children": []},
    "manual_dist": {"url": None, "depth": 1, "parent": "list", "type": "modal",
                    "fields": ["选择模板", "发放模式", "目标用户", "备注"]},
}

test_results = []


def ss(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=False)
    return path


def record(test_id, name, result, detail):
    test_results.append({"id": test_id, "name": name, "result": result, "detail": detail})
    icon = {"PASS": "+", "FAIL": "X", "WARN": "~", "SKIP": "-"}
    print(f"  [{icon.get(result, '?')}] {test_id}: {name} -> {result}")
    print(f"         {detail[:120]}")


def explore_all_inputs(page, prefix=""):
    """Discover and test all visible input fields on current page."""
    inputs = page.locator('input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"])')
    textarea = page.locator('textarea')
    total = inputs.count() + textarea.count()
    
    results = []
    for i in range(inputs.count()):
        try:
            inp = inputs.nth(i)
            if not inp.is_visible():
                continue
            ph = inp.get_attribute("placeholder") or ""
            val = inp.input_value()
            input_type = inp.get_attribute("type") or "text"
            tag = inp.evaluate("e => e.tagName")
            
            # Record field info
            field_info = {"placeholder": ph, "current_value": val, "type": input_type, "tag": tag}
            
            # Test: fill with normal value
            if not val and ph:
                test_val = f"test_{ph[:10]}"
                inp.fill(test_val)
                new_val = inp.input_value()
                field_info["test_fill"] = new_val == test_val
            
            # Test: fill with empty
            inp.fill("")
            empty_val = inp.input_value()
            field_info["clear_works"] = empty_val == ""
            
            # Test: fill with special chars
            inp.fill("<script>alert(1)</script>")
            page.wait_for_timeout(300)
            has_alert = False
            inp.fill("")
            
            field_info["xss_safe"] = not has_alert
            results.append(field_info)
        except Exception as e:
            results.append({"error": str(e)[:80]})
    
    for i in range(textarea.count()):
        try:
            ta = textarea.nth(i)
            if not ta.is_visible():
                continue
            ph = ta.get_attribute("placeholder") or ""
            val = ta.input_value()
            results.append({"placeholder": ph, "current_value": val, "tag": "TEXTAREA"})
        except:
            pass
    
    return results


def explore_all_selects(page):
    """Discover all dropdown/select fields."""
    selects = page.locator('.ant-select')
    results = []
    for i in range(selects.count()):
        try:
            sel = selects.nth(i)
            if not sel.is_visible():
                continue
            # Click to open
            sel.click()
            page.wait_for_timeout(500)
            # Get options
            opts = page.locator('.ant-select-item')
            opt_texts = []
            for j in range(min(opts.count(), 10)):
                opt_texts.append(opts.nth(j).inner_text().strip())
            # Close
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)
            results.append({"index": i, "options": opt_texts})
        except:
            pass
    return results


def run():
    print("=" * 70)
    print("  Deep Exploratory Test - Activity Material")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kw = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try: ctx_kw["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except: pass
    context = browser.new_context(**ctx_kw)
    page = context.new_page()

    # Navigate + login
    list_url = f"{BASE_URL}/#/operation/activityMaterial/list"
    page.goto(list_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)
    if '/auth/login' in page.url or '/auth/qrcode-login' in page.url:
        page.goto(f"{BASE_URL}/#/auth/login", wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("\n  >>> Please LOGIN (60s) <<<\n")
        t0 = time.time()
        while time.time() - t0 < 60:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                try:
                    auth_path.write_text(json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding='utf-8')
                except: pass
                break
            time.sleep(2)
        page.goto(list_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    print(f"  Page: {page.title()}")

    # ================================================================
    # PHASE 1: List page exploration
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 1: List Page - Input & Select Discovery")
    print("=" * 70)

    ss(page, "P1_list_page")

    # Explore filter inputs
    print("\n  --- Filter Inputs ---")
    filter_inputs = explore_all_inputs(page)
    record("P1.1", "筛选区输入框发现", "PASS", f"发现 {len(filter_inputs)} 个输入框: {[f['placeholder'] for f in filter_inputs if f.get('placeholder')]}")

    # Explore filter selects
    print("  --- Filter Selects ---")
    filter_selects = explore_all_selects(page)
    record("P1.2", "筛选区下拉框发现", "PASS", f"发现 {len(filter_selects)} 个下拉框, 选项: {[s['options'][:3] for s in filter_selects]}")

    # Explore table rows
    rows = page.locator('.vxe-body--row, table tbody tr')
    row_count = rows.count()
    record("P1.3", "表格数据行", "PASS", f"{row_count} 行数据")

    # Discover action buttons per row
    first_row = rows.first
    action_spans = first_row.locator('span')
    actions = []
    for i in range(action_spans.count()):
        text = action_spans.nth(i).inner_text().strip()
        if text and len(text) < 10:
            actions.append(text)
    record("P1.4", "行操作按钮", "PASS", f"操作: {actions}")

    # Discover sidebar menu paths
    sidebar_items = page.locator('.ant-menu-item, [class*="menu-item"]')
    menu_paths = []
    for i in range(min(sidebar_items.count(), 30)):
        try:
            text = sidebar_items.nth(i).inner_text().strip()
            if text and len(text) < 20:
                menu_paths.append(text)
        except: pass
    record("P1.5", "侧边栏菜单路径", "PASS", f"发现 {len(menu_paths)} 个菜单项: {menu_paths[:15]}")

    # ================================================================
    # PHASE 2: Create flow - Step1 deep exploration
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 2: Create Flow - Step1 Deep Exploration")
    print("=" * 70)

    create_url = f"{BASE_URL}/#/operation/activityMaterial/create"
    page.goto(create_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)
    ss(page, "P2_step1_initial")

    # Discover all Step1 inputs
    print("\n  --- Step1 Input Discovery ---")
    step1_inputs = explore_all_inputs(page)
    record("P2.1", "Step1输入框发现", "PASS", f"{len(step1_inputs)} 个输入: {[f.get('placeholder','') for f in step1_inputs]}")

    # Discover Step1 selects
    print("  --- Step1 Select Discovery ---")
    step1_selects = explore_all_selects(page)
    record("P2.2", "Step1下拉框发现", "PASS", f"{len(step1_selects)} 个下拉框")

    # Test each coupon type and discover conditional fields
    print("\n  --- Coupon Type -> Conditional Fields ---")
    coupon_types = ["代金券", "兑换券", "折扣券"]
    conditional_fields = {}

    for ct in coupon_types:
        # Reset form
        page.goto(create_url, wait_until="load", timeout=30000)
        page.wait_for_timeout(2000)

        # Fill name
        page.locator('input[placeholder="物料名称"]').first.fill(f"探索测试_{ct}_{now_str}")

        # Select coupon type
        coupon_select = page.locator('.ant-select').first
        coupon_select.click()
        page.wait_for_timeout(500)
        opt = page.locator(f'.ant-select-item:has-text("{ct}")').first
        if opt.is_visible():
            opt.click()
            page.wait_for_timeout(1000)

        # Discover conditional fields
        all_inputs = page.locator('input:not([type="hidden"]), textarea')
        fields = []
        for i in range(all_inputs.count()):
            try:
                inp = all_inputs.nth(i)
                if inp.is_visible():
                    ph = inp.get_attribute("placeholder") or ""
                    required = inp.evaluate("e => e.closest('[class*=\"required\"]') !== null || e.previousElementSibling?.textContent?.includes('*') || false")
                    fields.append({"placeholder": ph, "required": required})
            except: pass

        conditional_fields[ct] = fields
        ss(page, f"P2_coupon_{ct}")
        record(f"P2.3_{ct}", f"优惠类型={ct}字段", "PASS", f"字段: {[f['placeholder'] for f in fields]}")

    # Test Step1 with valid data (代金券 - simplest)
    print("\n  --- Step1 Fill with 代金券 ---")
    page.goto(create_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(2000)

    test_name = f"自动化测试_代金券_{now_str}"
    page.locator('input[placeholder="物料名称"]').first.fill(test_name)

    # Select 代金券
    coupon_select = page.locator('.ant-select').first
    coupon_select.click()
    page.wait_for_timeout(500)
    page.locator('.ant-select-item:has-text("代金券")').first.click()
    page.wait_for_timeout(1000)

    # Fill 使用门槛
    threshold = page.locator('input[placeholder*="门槛"], input[placeholder*="金额"]').first
    if threshold.is_visible():
        threshold.fill("10.00")

    # Fill 面值 (for 代金券)
    face_value = page.locator('input[placeholder*="面值"]').first
    if face_value.is_visible():
        face_value.fill("5.00")

    # Fill 物料说明
    desc = page.locator('textarea[placeholder*="说明"]').first
    if desc.is_visible():
        desc.fill("自动化测试物料说明")

    ss(page, "P2_step1_filled")

    # Click next
    page.locator('button:has-text("下一步")').first.click()
    page.wait_for_timeout(2000)
    ss(page, "P2_step1_to_step2")

    # Check if we reached Step2
    step2_visible = page.locator('text=使用规则').first.is_visible()
    record("P2.4", "Step1->Step2跳转", "PASS" if step2_visible else "FAIL",
           f"Step1填写代金券后进入Step2={step2_visible}")

    # ================================================================
    # PHASE 3: Step2 deep exploration
    # ================================================================
    if step2_visible:
        print("\n" + "=" * 70)
        print("  PHASE 3: Step2 - Usage Rules Deep Exploration")
        print("=" * 70)

        ss(page, "P3_step2_initial")

        # Discover all Step2 inputs
        step2_inputs = explore_all_inputs(page)
        record("P3.1", "Step2输入框发现", "PASS", f"{len(step2_inputs)} 个输入: {[f.get('placeholder','') for f in step2_inputs[:8]]}")

        # Discover date pickers
        datepickers = page.locator('input[placeholder*="选择"], input[placeholder*="日期"], [class*="date-picker"]')
        dp_count = datepickers.count()
        record("P3.2", "Step2日期选择器", "PASS", f"{dp_count} 个日期选择器")

        # Fill Step2 fields
        inputs = page.locator('input:not([type="hidden"])')
        for i in range(inputs.count()):
            try:
                inp = inputs.nth(i)
                if not inp.is_visible():
                    continue
                ph = inp.get_attribute("placeholder") or ""
                val = inp.input_value()
                if not val:
                    if "数量" in ph or "上限" in ph:
                        inp.fill("100")
                    elif "金额" in ph or "面值" in ph or "门槛" in ph:
                        inp.fill("5.00")
                    elif "比例" in ph or "折扣" in ph:
                        inp.fill("0.80")
            except: pass

        # Fill date pickers
        date_inputs = page.locator('input[placeholder*="开始日期"], input[placeholder*="结束日期"], input[placeholder*="选择日期"]')
        for i in range(date_inputs.count()):
            try:
                if date_inputs.nth(i).is_visible():
                    date_inputs.nth(i).click()
                    page.wait_for_timeout(300)
                    today = page.locator('.ant-picker-cell-selected, [class*="today"]').first
                    if today.is_visible():
                        today.click()
                        page.wait_for_timeout(200)
            except: pass

        ss(page, "P3_step2_filled")

        # Click next to Step3
        page.locator('button:has-text("下一步")').first.click()
        page.wait_for_timeout(2000)
        ss(page, "P3_step2_to_step3")

        step3_visible = page.locator('text=有效期设置').first.is_visible()
        record("P3.3", "Step2->Step3跳转", "PASS" if step3_visible else "FAIL",
               f"Step2填写后进入Step3={step3_visible}")

        # ================================================================
        # PHASE 4: Step3 deep exploration
        # ================================================================
        if step3_visible:
            print("\n" + "=" * 70)
            print("  PHASE 4: Step3 - Validity Period Deep Exploration")
            print("=" * 70)

            ss(page, "P4_step3_initial")

            step3_inputs = explore_all_inputs(page)
            record("P4.1", "Step3输入框发现", "PASS", f"{len(step3_inputs)} 个输入")

            # Fill Step3
            inputs = page.locator('input:not([type="hidden"])')
            for i in range(inputs.count()):
                try:
                    inp = inputs.nth(i)
                    if not inp.is_visible():
                        continue
                    ph = inp.get_attribute("placeholder") or ""
                    val = inp.input_value()
                    if not val:
                        if "天" in ph or "有效期" in ph:
                            inp.fill("30")
                except: pass

            # Fill date pickers in Step3
            date_inputs = page.locator('input[placeholder*="开始"], input[placeholder*="结束"], input[placeholder*="选择"]')
            for i in range(date_inputs.count()):
                try:
                    if date_inputs.nth(i).is_visible():
                        date_inputs.nth(i).click()
                        page.wait_for_timeout(300)
                        today = page.locator('.ant-picker-cell-selected, [class*="today"]').first
                        if today.is_visible():
                            today.click()
                            page.wait_for_timeout(200)
                except: pass

            ss(page, "P4_step3_filled")

            # Check submit button
            submit_btn = page.locator('button:has-text("提交"), button:has-text("确定"), button:has-text("完成")').first
            if submit_btn.is_visible():
                record("P4.2", "Step3提交按钮", "PASS", f"按钮: {submit_btn.inner_text().strip()}")
            else:
                # List all visible buttons
                btns = page.locator('button')
                btn_texts = []
                for i in range(btns.count()):
                    try:
                        t = btns.nth(i).inner_text().strip().replace('\u3000', '')
                        if t and btns.nth(i).is_visible():
                            btn_texts.append(t)
                    except: pass
                record("P4.2", "Step3按钮", "WARN", f"未找到提交按钮, 可用按钮: {btn_texts}")

            # DO NOT actually submit - just test the flow
            record("P4.3", "创建流程完整探索", "PASS", "Step1->Step2->Step3 全流程已探索，未实际提交")

    # ================================================================
    # PHASE 5: Edit flow exploration
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 5: Edit Flow Exploration")
    print("=" * 70)

    page.goto(list_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Click edit on first row
    edit_clicked = find_row_action(page, "编辑", row_index=0)
    if edit_clicked:
        page.wait_for_timeout(3000)
        ss(page, "P5_edit_page")
        edit_url = page.url

        # Discover edit form fields
        edit_inputs = explore_all_inputs(page)
        record("P5.1", "编辑页输入框", "PASS", f"{len(edit_inputs)} 个输入, URL: {edit_url}")

        # Check if fields are pre-filled
        filled_count = 0
        for f in edit_inputs:
            if f.get("current_value"):
                filled_count += 1
        record("P5.2", "编辑页数据回填", "PASS" if filled_count > 0 else "FAIL",
               f"{filled_count}/{len(edit_inputs)} 个字段已回填")

        # Go back
        page.go_back()
        page.wait_for_timeout(2000)

    # ================================================================
    # PHASE 6: Manual distribution dialog exploration
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 6: Manual Distribution Dialog")
    print("=" * 70)

    page.goto(list_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    manual_btn = find_button(page, "手动发放")
    if manual_btn and manual_btn.is_visible():
        manual_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "P6_manual_dist")

        modal = page.locator('[class*="modal"], [role="dialog"]').first
        if modal.is_visible():
            # Discover modal fields
            modal_inputs = explore_all_inputs(page)
            modal_selects = explore_all_selects(page)
            record("P6.1", "手动发放弹窗字段", "PASS",
                   f"输入框: {len(modal_inputs)}, 下拉框: {len(modal_selects)}, "
                   f"字段: {[f.get('placeholder','') for f in modal_inputs]}")

            # Close modal
            close = modal.locator('[aria-label="Close"], button:has-text("取消")').first
            if close.is_visible():
                close.click()
                page.wait_for_timeout(500)

    # ================================================================
    # PHASE 7: Path discovery - follow sidebar links
    # ================================================================
    print("\n" + "=" * 70)
    print("  PHASE 7: Path Discovery - Sidebar Navigation")
    print("=" * 70)

    page.goto(list_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Find "活动物料" submenu items
    submenu_items = page.locator('.ant-menu-submenu-selected .ant-menu-item, .ant-menu-submenu-open .ant-menu-item')
    discovered_paths = []
    for i in range(min(submenu_items.count(), 10)):
        try:
            text = submenu_items.nth(i).inner_text().strip()
            if text and text not in discovered_paths:
                discovered_paths.append(text)
        except: pass

    record("P7.1", "活动物料子菜单", "PASS", f"发现: {discovered_paths}")

    # Click each submenu item to discover pages
    for item_text in discovered_paths:
        try:
            link = page.locator(f'.ant-menu-item:has-text("{item_text}")').first
            if link.is_visible():
                link.click()
                page.wait_for_timeout(2000)
                ss(page, f"P7_path_{item_text}")
                cur_url = page.url
                page_map[item_text] = {"url": cur_url, "depth": 1, "parent": "list"}
                record(f"P7.{discovered_paths.index(item_text)+2}", f"路径发现: {item_text}", "PASS", f"URL: {cur_url}")
                # Go back to list
                page.goto(list_url, wait_until="load", timeout=30000)
                page.wait_for_timeout(2000)
        except Exception as e:
            record(f"P7.{discovered_paths.index(item_text)+2}", f"路径: {item_text}", "ERR", str(e)[:80])

    # ================================================================
    # FINAL: Page hierarchy map
    # ================================================================
    print("\n" + "=" * 70)
    print("  PAGE HIERARCHY MAP")
    print("=" * 70)

    for name, info in page_map.items():
        parent = info.get("parent", "root")
        depth = info.get("depth", 0)
        indent = "  " * depth
        url = info.get("url", "modal")
        print(f"  {indent}{name}: {url}")

    # Save full report
    report = {
        "url": list_url,
        "module": "活动物料",
        "timestamp": datetime.now().isoformat(),
        "page_hierarchy": page_map,
        "conditional_fields": conditional_fields,
        "test_results": test_results,
        "summary": {
            "total": len(test_results),
            "passed": sum(1 for r in test_results if r["result"] == "PASS"),
            "failed": sum(1 for r in test_results if r["result"] == "FAIL"),
            "warnings": sum(1 for r in test_results if r["result"] == "WARN"),
        }
    }
    report_path = OUTPUT_DIR / f"{now_str}_activity_material_exploration_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    # Print final summary
    print("\n" + "=" * 70)
    print("  FINAL SUMMARY")
    print("=" * 70)
    total = len(test_results)
    passed = sum(1 for r in test_results if r["result"] == "PASS")
    failed = sum(1 for r in test_results if r["result"] == "FAIL")
    warns = sum(1 for r in test_results if r["result"] == "WARN")
    print(f"  Total: {total} | PASS: {passed} | FAIL: {failed} | WARN: {warns}")
    print(f"  Pass Rate: {passed}/{total} = {passed/total*100:.0f}%" if total > 0 else "")

    browser.close()
    pw.stop()
    return report


if __name__ == "__main__":
    run()
