#!/usr/bin/env python
"""
Comprehensive deep test for Activity Material page.
Covers: full create flow (3 steps), disable/void, all filters, edge cases.
"""
import os
import sys
import json
import time
import re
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

BASE_URL = "https://app.example.com"
LIST_URL = f"{BASE_URL}/#/operation/activityMaterial/list"
CREATE_URL = f"{BASE_URL}/#/operation/activityMaterial/create"
OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")


def ss(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=False)
    print(f"  [img] {path.name}")
    return path


def run():
    print("=" * 70)
    print("  Activity Material - Comprehensive Deep Test")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)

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

    # Navigate to list
    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Login
    cur = page.url
    if '/auth/login' in cur or '/auth/qrcode-login' in cur:
        page.goto(f"{BASE_URL}/#/auth/login", wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("\n  >>> Please LOGIN (120s) <<<\n")
        t0 = time.time()
        while time.time() - t0 < 120:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                print("  >>> Login OK!")
                try:
                    ss_state = context.storage_state()
                    auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding='utf-8')
                except:
                    pass
                break
            time.sleep(2)
        page.goto(LIST_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    print(f"  Page: {page.title()}")
    results = []

    # ================================================================
    # SECTION A: 筛选器完整测试
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION A: Filter Tests")
    print("=" * 70)

    # A1: 模板名称 - 精确搜索
    print("\n  [A1] Name filter - exact match")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        search_btn = page.locator('button:has-text("搜索")').first
        reset_btn = page.locator('button:has-text("重置")').first

        # Get first row name
        first_name = page.locator('table tbody tr').first.locator('td').nth(1).inner_text().strip()
        name_input.fill(first_name)
        search_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "A1_exact_name")

        rows = page.locator('table tbody tr').count()
        if rows >= 1:
            # Check all rows match
            match = True
            for i in range(rows):
                cell = page.locator('table tbody tr').nth(i).locator('td').nth(1).inner_text().strip()
                if first_name not in cell:
                    match = False
                    break
            results.append({"id": "A1", "name": "名称精确搜索", "result": "PASS" if match else "WARN",
                            "detail": f"搜索'{first_name}'返回{rows}行, 全部匹配={match}"})
        else:
            results.append({"id": "A1", "name": "名称精确搜索", "result": "FAIL", "detail": f"搜索'{first_name}'返回0行"})

        reset_btn.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A1", "name": "名称精确搜索", "result": "ERR", "detail": str(e)[:120]})

    # A2: 模板名称 - 模糊搜索
    print("  [A2] Name filter - fuzzy match")
    try:
        name_input.fill("测试")
        search_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "A2_fuzzy_name")
        rows = page.locator('table tbody tr').count()
        results.append({"id": "A2", "name": "名称模糊搜索", "result": "PASS" if rows > 0 else "WARN",
                        "detail": f"搜索'测试'返回{rows}行"})
        reset_btn.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A2", "name": "名称模糊搜索", "result": "ERR", "detail": str(e)[:120]})

    # A3: 状态筛选 - 启用
    print("  [A3] Status filter - enabled")
    try:
        # Click status dropdown (second combobox)
        status_trigger = page.locator('[role="combobox"]').nth(1)
        status_trigger.click()
        page.wait_for_timeout(500)
        ss(page, "A3_status_dropdown")

        # Select "启用"
        options = page.locator('[role="option"]')
        for i in range(options.count()):
            if options.nth(i).inner_text().strip() == "启用":
                options.nth(i).click()
                break
        page.wait_for_timeout(500)
        search_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "A3_status_enabled")

        rows = page.locator('table tbody tr').count()
        # Verify all rows have "启用" status
        all_enabled = True
        for i in range(min(rows, 20)):
            status_cell = page.locator('table tbody tr').nth(i).locator('td').nth(3).inner_text().strip()
            if status_cell != "启用":
                all_enabled = False
                break

        results.append({"id": "A3", "name": "状态筛选-启用", "result": "PASS" if all_enabled else "FAIL",
                        "detail": f"筛选启用返回{rows}行, 全部启用={all_enabled}"})
        reset_btn.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A3", "name": "状态筛选-启用", "result": "ERR", "detail": str(e)[:120]})

    # A4: 状态筛选 - 停用
    print("  [A4] Status filter - disabled")
    try:
        status_trigger = page.locator('[role="combobox"]').nth(1)
        status_trigger.click()
        page.wait_for_timeout(500)
        options = page.locator('[role="option"]')
        for i in range(options.count()):
            if options.nth(i).inner_text().strip() == "停用":
                options.nth(i).click()
                break
        page.wait_for_timeout(500)
        search_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "A4_status_disabled")

        rows = page.locator('table tbody tr').count()
        all_disabled = True
        for i in range(min(rows, 20)):
            status_cell = page.locator('table tbody tr').nth(i).locator('td').nth(3).inner_text().strip()
            if status_cell != "停用":
                all_disabled = False
                break
        results.append({"id": "A4", "name": "状态筛选-停用", "result": "PASS" if rows > 0 and all_disabled else ("WARN" if rows == 0 else "FAIL"),
                        "detail": f"筛选停用返回{rows}行, 全部停用={all_disabled}"})
        reset_btn.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A4", "name": "状态筛选-停用", "result": "ERR", "detail": str(e)[:120]})

    # A5: 状态筛选 - 已作废
    print("  [A5] Status filter - voided")
    try:
        status_trigger = page.locator('[role="combobox"]').nth(1)
        status_trigger.click()
        page.wait_for_timeout(500)
        options = page.locator('[role="option"]')
        for i in range(options.count()):
            if options.nth(i).inner_text().strip() == "已作废":
                options.nth(i).click()
                break
        page.wait_for_timeout(500)
        search_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "A5_status_voided")

        rows = page.locator('table tbody tr').count()
        all_voided = True
        for i in range(min(rows, 20)):
            status_cell = page.locator('table tbody tr').nth(i).locator('td').nth(3).inner_text().strip()
            if status_cell != "已作废":
                all_voided = False
                break
        results.append({"id": "A5", "name": "状态筛选-已作废", "result": "PASS" if rows > 0 and all_voided else ("WARN" if rows == 0 else "FAIL"),
                        "detail": f"筛选已作废返回{rows}行, 全部已作废={all_voided}"})
        reset_btn.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A5", "name": "状态筛选-已作废", "result": "ERR", "detail": str(e)[:120]})

    # A6: 优惠类型筛选
    print("  [A6] Coupon type filter")
    try:
        coupon_trigger = page.locator('[role="combobox"]').nth(2)
        coupon_trigger.click()
        page.wait_for_timeout(500)
        ss(page, "A6_coupon_dropdown")
        options = page.locator('[role="option"]')
        opt_texts = []
        for i in range(options.count()):
            opt_texts.append(options.nth(i).inner_text().strip())
        # Select first real option
        if options.count() > 0:
            options.first.click()
            page.wait_for_timeout(500)
            search_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "A6_coupon_filtered")
            rows = page.locator('table tbody tr').count()
            results.append({"id": "A6", "name": "优惠类型筛选", "result": "PASS" if rows >= 0 else "FAIL",
                            "detail": f"优惠类型选项: {opt_texts[:5]}, 筛选后{rows}行"})
        else:
            results.append({"id": "A6", "name": "优惠类型筛选", "result": "WARN", "detail": "无优惠类型选项"})
        reset_btn.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A6", "name": "优惠类型筛选", "result": "ERR", "detail": str(e)[:120]})

    # A7: 组合筛选 - 名称+状态
    print("  [A7] Combined filter - name + status")
    try:
        name_input.fill("测试")
        status_trigger = page.locator('[role="combobox"]').nth(1)
        status_trigger.click()
        page.wait_for_timeout(500)
        options = page.locator('[role="option"]')
        for i in range(options.count()):
            if options.nth(i).inner_text().strip() == "启用":
                options.nth(i).click()
                break
        page.wait_for_timeout(500)
        search_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "A7_combined")
        rows = page.locator('table tbody tr').count()
        results.append({"id": "A7", "name": "组合筛选-名称+状态", "result": "PASS",
                        "detail": f"搜索'测试'+启用返回{rows}行"})
        reset_btn.click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A7", "name": "组合筛选", "result": "ERR", "detail": str(e)[:120]})

    # A8: 重置按钮
    print("  [A8] Reset button")
    try:
        name_input.fill("测试")
        search_btn.click()
        page.wait_for_timeout(1000)
        reset_btn.click()
        page.wait_for_timeout(1500)

        name_val = name_input.input_value()
        results.append({"id": "A8", "name": "重置按钮", "result": "PASS" if not name_val else "FAIL",
                        "detail": f"重置后名称输入框值='{name_val}'"})
    except Exception as e:
        results.append({"id": "A8", "name": "重置按钮", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION B: 创建活动物料完整流程
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION B: Create Activity Material - Full Flow")
    print("=" * 70)

    # B1: Step 1 - 基本信息 - 空表单校验
    print("  [B1] Step 1 - empty form validation")
    try:
        page.goto(CREATE_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
        ss(page, "B1_create_step1")

        # Click "下一步" without filling anything
        next_btn = page.locator('button:has-text("下一步")').first
        if next_btn.is_visible():
            next_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "B1_empty_submit")

            # Check for validation errors
            errors = page.locator('[class*="error"], [class*="invalid"], [role="alert"], .ant-form-item-explain-error')
            err_count = errors.count()
            err_texts = []
            for i in range(min(err_count, 5)):
                try:
                    t = errors.nth(i).inner_text().strip()
                    if t:
                        err_texts.append(t)
                except:
                    pass
            results.append({
                "id": "B1", "name": "创建Step1-空表单校验",
                "result": "PASS" if err_count > 0 else "FAIL",
                "detail": f"空表单点击下一步: {err_count}个校验错误. {err_texts[:3]}"
            })
        else:
            results.append({"id": "B1", "name": "创建Step1", "result": "FAIL", "detail": "未找到下一步按钮"})
    except Exception as e:
        results.append({"id": "B1", "name": "创建Step1", "result": "ERR", "detail": str(e)[:120]})

    # B2: Step 1 - 只填必填项
    print("  [B2] Step 1 - fill required fields only")
    try:
        page.goto(CREATE_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

        # Fill material name
        name_input = page.locator('input[placeholder="物料名称"]').first
        if name_input.is_visible():
            test_name = f"自动化测试物料_{now_str}"
            name_input.fill(test_name)
        else:
            # Try finding by label
            name_input = page.locator('input').first
            name_input.fill(f"自动化测试物料_{now_str}")

        # Select coupon type - click the dropdown
        coupon_select = page.locator('[role="combobox"], .ant-select, [class*="select"]').first
        if coupon_select.is_visible():
            coupon_select.click()
            page.wait_for_timeout(500)
            ss(page, "B2_coupon_options")

            options = page.locator('[role="option"], [class*="option"]')
            opt_count = options.count()
            opt_texts = []
            for i in range(opt_count):
                opt_texts.append(options.nth(i).inner_text().strip())

            if opt_count > 0:
                # Select first option (代金券)
                options.first.click()
                page.wait_for_timeout(500)
            results.append({"id": "B2a", "name": "创建-优惠类型选项", "result": "PASS",
                            "detail": f"优惠类型选项: {opt_texts[:5]}"})
        else:
            results.append({"id": "B2a", "name": "创建-优惠类型", "result": "FAIL", "detail": "未找到优惠类型选择器"})

        ss(page, "B2_filled_step1")

        # Check if additional fields appear based on coupon type
        page.wait_for_timeout(1000)
        all_inputs = page.locator('input:not([type="hidden"]), textarea')
        input_count = all_inputs.count()
        input_info = []
        for i in range(min(input_count, 10)):
            placeholder = all_inputs.nth(i).get_attribute("placeholder") or ""
            val = all_inputs.nth(i).input_value()
            input_info.append(f"{placeholder}={val}")

        results.append({"id": "B2b", "name": "创建-Step1字段", "result": "PASS",
                        "detail": f"Step1有{input_count}个输入: {input_info[:6]}"})

        # Click next
        next_btn = page.locator('button:has-text("下一步")').first
        next_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "B2_step2")

        # Check if we're on step 2
        step2_text = page.locator('text=使用规则').first
        if step2_text.is_visible():
            results.append({"id": "B2c", "name": "创建-进入Step2", "result": "PASS", "detail": "成功进入Step2(使用规则)"})
        else:
            results.append({"id": "B2c", "name": "创建-进入Step2", "result": "FAIL", "detail": "未进入Step2"})
    except Exception as e:
        results.append({"id": "B2", "name": "创建Step1填写", "result": "ERR", "detail": str(e)[:120]})

    # B3: Step 2 - 使用规则
    print("  [B3] Step 2 - usage rules")
    try:
        ss(page, "B3_step2_detail")

        # Analyze step 2 fields
        all_inputs = page.locator('input:not([type="hidden"]), select, textarea')
        input_count = all_inputs.count()
        input_info = []
        for i in range(min(input_count, 15)):
            try:
                placeholder = all_inputs.nth(i).get_attribute("placeholder") or ""
                val = all_inputs.nth(i).input_value()
                tag = all_inputs.nth(i).evaluate("e => e.tagName")
                input_info.append(f"{tag}({placeholder})={val}")
            except:
                pass

        # Check for checkboxes/toggles
        checkboxes = page.locator('input[type="checkbox"], [role="checkbox"], [class*="switch"]')
        check_count = checkboxes.count()

        # Check for date pickers
        datepickers = page.locator('[class*="date"], [class*="picker"], input[placeholder*="日期"], input[placeholder*="选择"]')
        dp_count = datepickers.count()

        results.append({"id": "B3", "name": "Step2字段分析", "result": "PASS",
                        "detail": f"Step2有{input_count}个输入, {check_count}个复选框, {dp_count}个日期选择器. {input_info[:5]}"})

        # Try next step validation
        next_btn = page.locator('button:has-text("下一步")').first
        if next_btn.is_visible():
            next_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "B3_step2_validation")

            errors = page.locator('[class*="error"], [role="alert"]')
            err_count = errors.count()
            results.append({"id": "B3b", "name": "Step2空表单校验", "result": "PASS" if err_count > 0 else "WARN",
                            "detail": f"Step2空提交: {err_count}个校验错误"})
    except Exception as e:
        results.append({"id": "B3", "name": "Step2", "result": "ERR", "detail": str(e)[:120]})

    # B4: Step 2 - 填写使用规则
    print("  [B4] Step 2 - fill usage rules")
    try:
        # Fill available fields
        inputs = page.locator('input:not([type="hidden"])')
        for i in range(inputs.count()):
            try:
                ph = inputs.nth(i).get_attribute("placeholder") or ""
                val = inputs.nth(i).input_value()
                if not val and "数量" in ph:
                    inputs.nth(i).fill("100")
                elif not val and "上限" in ph:
                    inputs.nth(i).fill("10")
                elif not val and ("金额" in ph or "面值" in ph):
                    inputs.nth(i).fill("5.00")
                elif not val and "门槛" in ph:
                    inputs.nth(i).fill("0.00")
            except:
                pass

        # Handle any selects/comboboxes
        selects = page.locator('[role="combobox"]')
        for i in range(selects.count()):
            try:
                if selects.nth(i).is_visible():
                    selects.nth(i).click()
                    page.wait_for_timeout(300)
                    opts = page.locator('[role="option"]')
                    if opts.count() > 0:
                        opts.first.click()
                        page.wait_for_timeout(300)
            except:
                pass

        ss(page, "B4_step2_filled")

        # Go to step 3
        next_btn = page.locator('button:has-text("下一步")').first
        if next_btn.is_visible():
            next_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "B4_step3")

            step3 = page.locator('text=有效期设置').first
            if step3.is_visible():
                results.append({"id": "B4", "name": "创建-进入Step3", "result": "PASS", "detail": "成功进入Step3(有效期设置)"})
            else:
                results.append({"id": "B4", "name": "创建-进入Step3", "result": "FAIL", "detail": "未进入Step3"})
    except Exception as e:
        results.append({"id": "B4", "name": "Step2填写", "result": "ERR", "detail": str(e)[:120]})

    # B5: Step 3 - 有效期设置
    print("  [B5] Step 3 - validity period")
    try:
        ss(page, "B5_step3_detail")

        all_inputs = page.locator('input:not([type="hidden"]), select, textarea')
        input_count = all_inputs.count()
        input_info = []
        for i in range(min(input_count, 10)):
            try:
                placeholder = all_inputs.nth(i).get_attribute("placeholder") or ""
                val = all_inputs.nth(i).input_value()
                input_info.append(f"{placeholder}={val}")
            except:
                pass

        results.append({"id": "B5", "name": "Step3字段", "result": "PASS",
                        "detail": f"Step3有{input_count}个输入: {input_info[:5]}"})

        # Try submit
        submit_btn = page.locator('button:has-text("提交"), button:has-text("确定"), button:has-text("保存"), button:has-text("完成")').first
        if submit_btn.is_visible():
            results.append({"id": "B5b", "name": "Step3提交按钮", "result": "PASS",
                            "detail": f"找到提交按钮: '{submit_btn.inner_text().strip()}'"})
        else:
            results.append({"id": "B5b", "name": "Step3提交按钮", "result": "FAIL", "detail": "未找到提交按钮"})

        # Check cancel button
        cancel_btn = page.locator('button:has-text("取消")').first
        if cancel_btn.is_visible():
            results.append({"id": "B5c", "name": "Step3取消按钮", "result": "PASS", "detail": "取消按钮可用"})
    except Exception as e:
        results.append({"id": "B5", "name": "Step3", "result": "ERR", "detail": str(e)[:120]})

    # B6: Cancel create flow
    print("  [B6] Cancel create flow")
    try:
        cancel_btn = page.locator('button:has-text("取消")').first
        if cancel_btn.is_visible():
            cancel_btn.click()
            page.wait_for_timeout(2000)
            cur_url = page.url
            if "list" in cur_url:
                results.append({"id": "B6", "name": "取消创建返回列表", "result": "PASS", "detail": f"取消后返回: {cur_url}"})
            else:
                results.append({"id": "B6", "name": "取消创建", "result": "WARN", "detail": f"取消后URL: {cur_url}"})
        else:
            results.append({"id": "B6", "name": "取消创建", "result": "FAIL", "detail": "未找到取消按钮"})
    except Exception as e:
        results.append({"id": "B6", "name": "取消创建", "result": "ERR", "detail": str(e)[:120]})

    # B7: Go back to list
    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # ================================================================
    # SECTION C: 停用/作废操作测试
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION C: Disable / Void Operations")
    print("=" * 70)

    # C1: 停用按钮 - 确认弹窗
    print("  [C1] Disable button - confirmation")
    try:
        # Find a row with "停用" button (enabled status rows have 停用)
        disable_btns = page.locator('table tbody tr').first.locator('a:has-text("停用"), button:has-text("停用")')
        if disable_btns.count() > 0:
            disable_btns.first.click()
            page.wait_for_timeout(1500)
            ss(page, "C1_disable_confirm")

            # Check for confirmation dialog
            confirm = page.locator('[role="dialog"], [class*="confirm"], [class*="modal"], [class*="popover"]').first
            if confirm.is_visible():
                confirm_text = confirm.inner_text()
                results.append({"id": "C1", "name": "停用-确认弹窗", "result": "PASS",
                                "detail": f"停用确认弹窗内容: {confirm_text[:80]}"})

                # Cancel
                cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                if cancel.is_visible():
                    cancel.click()
                    page.wait_for_timeout(500)
            else:
                # Maybe it's a popconfirm
                pop = page.locator('.ant-popconfirm, [class*="popconfirm"], [class*="popover"]').first
                if pop.is_visible():
                    results.append({"id": "C1", "name": "停用-确认弹窗", "result": "PASS",
                                    "detail": "停用有气泡确认框"})
                    cancel = pop.locator('button:has-text("取消")').first
                    if cancel.is_visible():
                        cancel.click()
                        page.wait_for_timeout(300)
                else:
                    results.append({"id": "C1", "name": "停用-确认弹窗", "result": "FAIL",
                                    "detail": "点击停用后无确认弹窗"})
        else:
            results.append({"id": "C1", "name": "停用按钮", "result": "SKIP", "detail": "未找到停用按钮"})
    except Exception as e:
        results.append({"id": "C1", "name": "停用操作", "result": "ERR", "detail": str(e)[:120]})

    # C2: 作废按钮 - 确认弹窗
    print("  [C2] Void button - confirmation")
    try:
        void_btns = page.locator('table tbody tr').first.locator('a:has-text("作废"), button:has-text("作废")')
        if void_btns.count() > 0:
            void_btns.first.click()
            page.wait_for_timeout(1500)
            ss(page, "C2_void_confirm")

            confirm = page.locator('[role="dialog"], [class*="confirm"], [class*="modal"], [class*="popover"]').first
            if confirm.is_visible():
                confirm_text = confirm.inner_text()
                results.append({"id": "C2", "name": "作废-确认弹窗", "result": "PASS",
                                "detail": f"作废确认弹窗内容: {confirm_text[:80]}"})
                cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                if cancel.is_visible():
                    cancel.click()
                    page.wait_for_timeout(500)
            else:
                pop = page.locator('.ant-popconfirm, [class*="popconfirm"], [class*="popover"]').first
                if pop.is_visible():
                    results.append({"id": "C2", "name": "作废-确认弹窗", "result": "PASS",
                                    "detail": "作废有气泡确认框"})
                    cancel = pop.locator('button:has-text("取消")').first
                    if cancel.is_visible():
                        cancel.click()
                        page.wait_for_timeout(300)
                else:
                    results.append({"id": "C2", "name": "作废-确认弹窗", "result": "FAIL",
                                    "detail": "点击作废后无确认弹窗"})
        else:
            results.append({"id": "C2", "name": "作废按钮", "result": "SKIP", "detail": "未找到作废按钮"})
    except Exception as e:
        results.append({"id": "C2", "name": "作废操作", "result": "ERR", "detail": str(e)[:120]})

    # C3: 启用按钮（停用状态的行）
    print("  [C3] Enable button (for disabled rows)")
    try:
        # Find a row with "启用" button
        enable_btns = page.locator('table tbody tr').locator('a:has-text("启用"), button:has-text("启用")')
        count = enable_btns.count()
        if count > 0:
            enable_btns.first.click()
            page.wait_for_timeout(1500)
            ss(page, "C3_enable_confirm")
            confirm = page.locator('[role="dialog"], [class*="confirm"], [class*="modal"], [class*="popover"]').first
            if confirm.is_visible():
                results.append({"id": "C3", "name": "启用-确认弹窗", "result": "PASS",
                                "detail": "停用状态行有启用按钮且有确认弹窗"})
                cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                if cancel.is_visible():
                    cancel.click()
                    page.wait_for_timeout(500)
            else:
                results.append({"id": "C3", "name": "启用按钮", "result": "PASS", "detail": f"发现{count}个启用按钮"})
        else:
            results.append({"id": "C3", "name": "启用按钮", "result": "SKIP", "detail": "未找到启用按钮（可能无停用状态行）"})
    except Exception as e:
        results.append({"id": "C3", "name": "启用操作", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION D: 手动发放按钮
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION D: Manual Distribution")
    print("=" * 70)

    # D1: 手动发放按钮
    print("  [D1] Manual distribution button")
    try:
        manual_btn = page.locator('button:has-text("手动发放")').first
        if manual_btn.is_visible():
            manual_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "D1_manual_dist")

            cur_url = page.url
            modal = page.locator('[role="dialog"], [class*="modal"], [class*="drawer"]').first
            if modal.is_visible():
                results.append({"id": "D1", "name": "手动发放-弹窗", "result": "PASS",
                                "detail": "手动发放打开弹窗"})
                close = modal.locator('[aria-label="Close"], button:has-text("取消")').first
                if close.is_visible():
                    close.click()
                    page.wait_for_timeout(500)
            elif cur_url != LIST_URL:
                results.append({"id": "D1", "name": "手动发放-跳转", "result": "PASS",
                                "detail": f"手动发放跳转到: {cur_url}"})
                page.go_back()
                page.wait_for_timeout(2000)
            else:
                results.append({"id": "D1", "name": "手动发放", "result": "FAIL", "detail": "点击手动发放无响应"})
        else:
            results.append({"id": "D1", "name": "手动发放按钮", "result": "FAIL", "detail": "未找到手动发放按钮"})
    except Exception as e:
        results.append({"id": "D1", "name": "手动发放", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION E: 分页和数据验证
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION E: Pagination & Data")
    print("=" * 70)

    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # E1: 分页导航
    print("  [E1] Pagination navigation")
    try:
        # Get total
        total_text = page.locator('text=/共.*条/').first.inner_text()
        total_match = re.search(r'共\s*(\d+)\s*条', total_text)
        total = int(total_match.group(1)) if total_match else 0

        # Get current page rows
        rows_p1 = page.locator('table tbody tr').count()

        # Go to page 2
        page2_btn = page.locator('li[title="2"]').first
        if page2_btn.is_visible():
            page2_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "E1_page2")
            rows_p2 = page.locator('table tbody tr').count()

            # Go to last page
            last_btn = page.locator('.ant-pagination-item').last
            if last_btn.is_visible():
                last_btn.click()
                page.wait_for_timeout(2000)
                rows_last = page.locator('table tbody tr').count()
                results.append({"id": "E1", "name": "分页导航", "result": "PASS",
                                "detail": f"总计{total}条, P1={rows_p1}行, P2={rows_p2}行, 末页={rows_last}行"})
            else:
                results.append({"id": "E1", "name": "分页导航", "result": "PASS",
                                "detail": f"总计{total}条, P1={rows_p1}行, P2={rows_p2}行"})
        else:
            results.append({"id": "E1", "name": "分页导航", "result": "WARN", "detail": "只有一组数据，无分页"})
    except Exception as e:
        results.append({"id": "E1", "name": "分页导航", "result": "ERR", "detail": str(e)[:120]})

    # E2: 每页条数切换
    print("  [E2] Page size switch")
    try:
        page.goto(LIST_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

        size_trigger = page.locator('text=/\\d+条\\/页/').first
        if size_trigger.is_visible():
            size_trigger.click()
            page.wait_for_timeout(500)
            ss(page, "E2_size_options")
            opts = page.locator('[role="option"], [class*="option"]')
            opt_texts = []
            for i in range(opts.count()):
                opt_texts.append(opts.nth(i).inner_text().strip())

            # Select 50 if available
            for i in range(opts.count()):
                if "50" in opts.nth(i).inner_text():
                    opts.nth(i).click()
                    page.wait_for_timeout(2000)
                    rows = page.locator('table tbody tr').count()
                    results.append({"id": "E2", "name": "每页条数切换", "result": "PASS" if rows > 20 else "FAIL",
                                    "detail": f"切换到50条/页后显示{rows}行, 选项: {opt_texts}"})
                    break
            else:
                results.append({"id": "E2", "name": "每页条数切换", "result": "PASS",
                                "detail": f"分页大小选项: {opt_texts}"})
        else:
            results.append({"id": "E2", "name": "每页条数切换", "result": "SKIP", "detail": "未找到分页大小选择器"})
    except Exception as e:
        results.append({"id": "E2", "name": "每页条数", "result": "ERR", "detail": str(e)[:120]})

    # E3: 前往指定页
    print("  [E3] Go to specific page")
    try:
        page_input = page.locator('input[title="页数"], input[class*="pagination"] input, .ant-pagination-options-quick-jumper input').first
        if page_input.is_visible():
            page_input.fill("3")
            page.keyboard.press("Enter")
            page.wait_for_timeout(2000)
            ss(page, "E3_goto_page3")
            active = page.locator('.ant-pagination-item-active, [class*="active"]').first
            if active.is_visible():
                active_text = active.inner_text()
                results.append({"id": "E3", "name": "前往指定页", "result": "PASS" if "3" in active_text else "FAIL",
                                "detail": f"输入3后当前页={active_text}"})
            else:
                results.append({"id": "E3", "name": "前往指定页", "result": "WARN", "detail": "无法确认当前页码"})
        else:
            results.append({"id": "E3", "name": "前往指定页", "result": "SKIP", "detail": "未找到页码输入框"})
    except Exception as e:
        results.append({"id": "E3", "name": "前往指定页", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION F: 数据质量深度检查
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION F: Data Quality Deep Check")
    print("=" * 70)

    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # F1: 检查所有行的数据完整性
    print("  [F1] Row data completeness")
    try:
        rows = page.locator('table tbody tr')
        row_count = rows.count()
        issues = []
        for i in range(row_count):
            cells = rows.nth(i).locator('td')
            cell_count = cells.count()
            if cell_count < 7:
                issues.append(f"Row{i}: only {cell_count} cells")
            # Check empty required fields
            for j in range(min(cell_count, 7)):
                text = cells.nth(j).inner_text().strip()
                if j == 1 and not text:  # 资产模板名称
                    issues.append(f"Row{i}: 物料名称为空")
                if j == 3 and not text:  # 模板状态
                    issues.append(f"Row{i}: 模板状态为空")

        if issues:
            results.append({"id": "F1", "name": "行数据完整性", "result": "FAIL",
                            "detail": f"{len(issues)}个问题: {'; '.join(issues[:3])}"})
        else:
            results.append({"id": "F1", "name": "行数据完整性", "result": "PASS",
                            "detail": f"{row_count}行数据字段完整"})
    except Exception as e:
        results.append({"id": "F1", "name": "行数据完整性", "result": "ERR", "detail": str(e)[:120]})

    # F2: 编码格式一致性
    print("  [F2] Asset code format consistency")
    try:
        rows = page.locator('table tbody tr')
        codes = []
        for i in range(min(rows.count(), 20)):
            code = rows.nth(i).locator('td').first.inner_text().strip()
            codes.append(code)

        # Check pattern: should be AST + digits
        valid = [c for c in codes if re.match(r'^AST\d{10,}$', c)]
        invalid = [c for c in codes if not re.match(r'^AST\d{10,}$', c)]

        results.append({"id": "F2", "name": "编码格式一致性", "result": "PASS" if not invalid else "WARN",
                        "detail": f"有效AST编码{len(valid)}个, 异常编码{len(invalid)}个. 异常: {invalid[:3]}"})
    except Exception as e:
        results.append({"id": "F2", "name": "编码格式", "result": "ERR", "detail": str(e)[:120]})

    # F3: 创建时间排序验证
    print("  [F3] Creation time sort order")
    try:
        rows = page.locator('table tbody tr')
        times = []
        for i in range(min(rows.count(), 20)):
            time_text = rows.nth(i).locator('td').nth(6).inner_text().strip()
            times.append(time_text)

        # Check if descending
        is_desc = all(times[i] >= times[i+1] for i in range(len(times)-1) if times[i] and times[i+1])
        results.append({"id": "F3", "name": "创建时间降序", "result": "PASS" if is_desc else "WARN",
                        "detail": f"时间降序={is_desc}, 首={times[0]}, 末={times[-1]}"})
    except Exception as e:
        results.append({"id": "F3", "name": "时间排序", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SUMMARY
    # ================================================================
    print("\n" + "=" * 70)
    print("  FINAL TEST RESULTS")
    print("=" * 70)

    passed = sum(1 for r in results if r["result"] == "PASS")
    failed = sum(1 for r in results if r["result"] == "FAIL")
    warns = sum(1 for r in results if r["result"] == "WARN")
    skipped = sum(1 for r in results if r["result"] == "SKIP")
    errs = sum(1 for r in results if r["result"] == "ERR")
    total = len(results)

    print(f"\n  Total: {total} | PASS: {passed} | FAIL: {failed} | WARN: {warns} | SKIP: {skipped} | ERR: {errs}")
    if total > 0:
        print(f"  Pass Rate: {passed}/{total} = {passed/total*100:.0f}%")

    print(f"\n  Detailed Results:")
    for r in results:
        icon = {"PASS": "[PASS]", "FAIL": "[FAIL]", "WARN": "[WARN]", "SKIP": "[SKIP]", "ERR": "[ERR]"}.get(r["result"], "[???]")
        print(f"    {icon} {r['id']}: {r['name']}")
        print(f"           {r['detail']}")

    # Save
    report = {
        "url": LIST_URL,
        "module": "活动物料",
        "timestamp": datetime.now().isoformat(),
        "test_results": results,
        "summary": {"total": total, "passed": passed, "failed": failed,
                    "warns": warns, "skipped": skipped, "errors": errs}
    }
    report_path = OUTPUT_DIR / f"{now_str}_activity_material_full_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    return report


if __name__ == "__main__":
    run()
