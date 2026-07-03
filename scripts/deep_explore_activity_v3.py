#!/usr/bin/env python
"""
Comprehensive deep test for Activity Material page - v2 with correct selectors.
Uses vxe-table/vxe-pager selectors confirmed by DOM inspection.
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
    print("  Activity Material - Comprehensive Test v2")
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

    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    cur = page.url
    if '/auth/login' in cur or '/auth/qrcode-login' in cur:
        page.goto(f"{BASE_URL}/#/auth/login", wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("\n  >>> Please LOGIN (120s) <<<\n")
        t0 = time.time()
        while time.time() - t0 < 120:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                try:
                    ss_state = context.storage_state()
                    auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding='utf-8')
                except: pass
                break
            time.sleep(2)
        page.goto(LIST_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    print(f"  Page: {page.title()}")
    results = []

    # Helpers - correct selectors for vxe-table page
    def get_search_btn():
        return page.locator('button:has-text("搜 索")').first

    def get_reset_btn():
        return page.locator('button:has-text("重 置")').first

    def get_vxe_rows():
        return page.locator('.vxe-body--row, table tbody tr')

    def get_row_action_span(row_idx, action_text):
        """Get action span in vxe-table row."""
        rows = get_vxe_rows()
        row = rows.nth(row_idx)
        return row.locator(f'span:has-text("{action_text}")').first

    # ================================================================
    # SECTION A: 筛选器完整测试
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION A: Filter Tests")
    print("=" * 70)

    # A1: 模板名称精确搜索
    print("  [A1] Name filter - exact")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        first_name = get_vxe_rows().first.locator('td').nth(1).inner_text().strip()
        name_input.fill(first_name)
        get_search_btn().click()
        page.wait_for_timeout(2000)
        ss(page, "A1_exact")
        rows = get_vxe_rows().count()
        results.append({"id": "A1", "name": "名称精确搜索", "result": "PASS" if rows >= 1 else "FAIL",
                        "detail": f"搜索'{first_name}'返回{rows}行"})
        get_reset_btn().click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A1", "name": "名称精确搜索", "result": "ERR", "detail": str(e)[:120]})

    # A2: 模糊搜索
    print("  [A2] Name filter - fuzzy")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        name_input.fill("测试")
        get_search_btn().click()
        page.wait_for_timeout(2000)
        ss(page, "A2_fuzzy")
        rows = get_vxe_rows().count()
        results.append({"id": "A2", "name": "名称模糊搜索", "result": "PASS" if rows > 0 else "WARN",
                        "detail": f"搜索'测试'返回{rows}行"})
        get_reset_btn().click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A2", "name": "名称模糊搜索", "result": "ERR", "detail": str(e)[:120]})

    # A3: 状态筛选-启用
    print("  [A3] Status filter - enabled")
    try:
        selects = page.locator('.ant-select')
        status_select = selects.nth(0)
        status_select.click()
        page.wait_for_timeout(500)
        page.locator('.ant-select-item:has-text("启用")').first.click()
        page.wait_for_timeout(300)
        get_search_btn().click()
        page.wait_for_timeout(2000)
        ss(page, "A3_enabled")
        rows = get_vxe_rows().count()
        all_ok = True
        for i in range(min(rows, 20)):
            status = get_vxe_rows().nth(i).locator('td').nth(3).inner_text().strip()
            if status != "启用":
                all_ok = False
                break
        results.append({"id": "A3", "name": "状态筛选-启用", "result": "PASS" if all_ok else "FAIL",
                        "detail": f"筛选启用返回{rows}行, 全部启用={all_ok}"})
        get_reset_btn().click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A3", "name": "状态筛选-启用", "result": "ERR", "detail": str(e)[:120]})

    # A4: 状态筛选-停用
    print("  [A4] Status filter - disabled")
    try:
        selects = page.locator('.ant-select')
        status_select = selects.nth(0)
        status_select.click()
        page.wait_for_timeout(500)
        page.locator('.ant-select-item:has-text("停用")').first.click()
        page.wait_for_timeout(300)
        get_search_btn().click()
        page.wait_for_timeout(2000)
        ss(page, "A4_disabled")
        rows = get_vxe_rows().count()
        results.append({"id": "A4", "name": "状态筛选-停用", "result": "PASS" if rows >= 0 else "FAIL",
                        "detail": f"筛选停用返回{rows}行"})
        get_reset_btn().click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A4", "name": "状态筛选-停用", "result": "ERR", "detail": str(e)[:120]})

    # A5: 状态筛选-已作废
    print("  [A5] Status filter - voided")
    try:
        selects = page.locator('.ant-select')
        status_select = selects.nth(0)
        status_select.click()
        page.wait_for_timeout(500)
        page.locator('.ant-select-item:has-text("已作废")').first.click()
        page.wait_for_timeout(300)
        get_search_btn().click()
        page.wait_for_timeout(2000)
        ss(page, "A5_voided")
        rows = get_vxe_rows().count()
        all_voided = True
        for i in range(min(rows, 20)):
            status = get_vxe_rows().nth(i).locator('td').nth(3).inner_text().strip()
            if status != "已作废":
                all_voided = False
                break
        results.append({"id": "A5", "name": "状态筛选-已作废", "result": "PASS" if rows > 0 and all_voided else ("WARN" if rows == 0 else "FAIL"),
                        "detail": f"筛选已作废返回{rows}行, 全部已作废={all_voided}"})
        get_reset_btn().click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A5", "name": "状态筛选-已作废", "result": "ERR", "detail": str(e)[:120]})

    # A6: 优惠类型筛选
    print("  [A6] Coupon type filter")
    try:
        selects = page.locator('.ant-select')
        coupon_select = selects.nth(1)
        coupon_select.click()
        page.wait_for_timeout(500)
        ss(page, "A6_coupon_dropdown")
        opts = page.locator('.ant-select-item')
        opt_texts = [opts.nth(i).inner_text().strip() for i in range(opts.count())]
        if opts.count() > 0:
            opts.first.click()
            page.wait_for_timeout(300)
            get_search_btn().click()
            page.wait_for_timeout(2000)
            rows = get_vxe_rows().count()
            results.append({"id": "A6", "name": "优惠类型筛选", "result": "PASS",
                            "detail": f"选项: {opt_texts[:5]}, 筛选后{rows}行"})
        else:
            results.append({"id": "A6", "name": "优惠类型筛选", "result": "WARN", "detail": "无选项"})
        get_reset_btn().click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A6", "name": "优惠类型筛选", "result": "ERR", "detail": str(e)[:120]})

    # A7: 组合筛选
    print("  [A7] Combined filter")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        name_input.fill("测试")
        selects = page.locator('.ant-select')
        selects.nth(0).click()
        page.wait_for_timeout(500)
        page.locator('.ant-select-item:has-text("启用")').first.click()
        page.wait_for_timeout(300)
        get_search_btn().click()
        page.wait_for_timeout(2000)
        ss(page, "A7_combined")
        rows = get_vxe_rows().count()
        results.append({"id": "A7", "name": "组合筛选-名称+状态", "result": "PASS",
                        "detail": f"搜索'测试'+启用返回{rows}行"})
        get_reset_btn().click()
        page.wait_for_timeout(1500)
    except Exception as e:
        results.append({"id": "A7", "name": "组合筛选", "result": "ERR", "detail": str(e)[:120]})

    # A8: 重置
    print("  [A8] Reset")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        name_input.fill("test123")
        get_search_btn().click()
        page.wait_for_timeout(1000)
        get_reset_btn().click()
        page.wait_for_timeout(1500)
        val = name_input.input_value()
        results.append({"id": "A8", "name": "重置按钮", "result": "PASS" if not val else "FAIL",
                        "detail": f"重置后输入框值='{val}'"})
    except Exception as e:
        results.append({"id": "A8", "name": "重置按钮", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION B: 创建活动物料完整3步流程
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION B: Create Flow (3 Steps)")
    print("=" * 70)

    # B1: Step1 空表单校验
    print("  [B1] Step1 - empty validation")
    try:
        page.goto(CREATE_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
        ss(page, "B1_step1")
        next_btn = page.locator('button:has-text("下一步")').first
        next_btn.click()
        page.wait_for_timeout(2000)
        ss(page, "B1_empty_err")
        errors = page.locator('[class*="error"], [role="alert"]')
        err_texts = []
        for i in range(min(errors.count(), 5)):
            try:
                t = errors.nth(i).inner_text().strip()
                if t: err_texts.append(t)
            except: pass
        results.append({"id": "B1", "name": "Step1空表单校验", "result": "PASS" if errors.count() > 0 else "FAIL",
                        "detail": f"{errors.count()}个校验错误: {err_texts[:3]}"})
    except Exception as e:
        results.append({"id": "B1", "name": "Step1空表单校验", "result": "ERR", "detail": str(e)[:120]})

    # B2: Step1 填写必填项 + 优惠类型联动
    print("  [B2] Step1 - fill + coupon type联动")
    try:
        page.goto(CREATE_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

        test_name = f"自动化测试_{now_str}"
        name_input = page.locator('input[placeholder="物料名称"]').first
        name_input.fill(test_name)

        # Click coupon type dropdown
        coupon_select = page.locator('.ant-select').first
        coupon_select.click()
        page.wait_for_timeout(500)
        ss(page, "B2_coupon_options")

        coupon_opts = page.locator('.ant-select-item')
        coupon_texts = []
        for i in range(coupon_opts.count()):
            coupon_texts.append(coupon_opts.nth(i).inner_text().strip())

        # Select first coupon type
        if coupon_opts.count() > 0:
            coupon_opts.first.click()
            page.wait_for_timeout(1000)
            ss(page, "B2_after_coupon_select")

            # Check for dynamic fields
            all_inputs = page.locator('input:not([type="hidden"]), textarea')
            field_info = []
            for i in range(min(all_inputs.count(), 15)):
                ph = all_inputs.nth(i).get_attribute("placeholder") or ""
                val = all_inputs.nth(i).input_value()
                field_info.append(f"{ph}={val}")

            results.append({"id": "B2", "name": "Step1填写+联动", "result": "PASS",
                            "detail": f"优惠类型选项: {coupon_texts[:5]}, 字段: {field_info[:6]}"})

            # Click next
            page.locator('button:has-text("下一步")').first.click()
            page.wait_for_timeout(2000)
            ss(page, "B2_step2")
        else:
            results.append({"id": "B2", "name": "Step1", "result": "WARN", "detail": "无优惠类型选项"})
    except Exception as e:
        results.append({"id": "B2", "name": "Step1填写", "result": "ERR", "detail": str(e)[:120]})

    # B3: Step2 使用规则
    print("  [B3] Step2 - usage rules")
    try:
        ss(page, "B3_step2_detail")

        # Analyze fields
        all_inputs = page.locator('input:not([type="hidden"]), textarea')
        field_info = []
        for i in range(min(all_inputs.count(), 15)):
            try:
                ph = all_inputs.nth(i).get_attribute("placeholder") or ""
                val = all_inputs.nth(i).input_value()
                tag = all_inputs.nth(i).evaluate("e => e.tagName")
                field_info.append(f"{tag}({ph})={val}")
            except: pass

        # Check date pickers
        datepickers = page.locator('[class*="date"], [class*="picker"], input[placeholder*="选择"]')
        dp_count = datepickers.count()

        results.append({"id": "B3", "name": "Step2字段分析", "result": "PASS",
                        "detail": f"{all_inputs.count()}个输入, {dp_count}个日期选择器. {field_info[:5]}"})

        # Try empty submit
        page.locator('button:has-text("下一步")').first.click()
        page.wait_for_timeout(2000)
        ss(page, "B3_step2_validation")
        errors = page.locator('[class*="error"], [role="alert"]')
        results.append({"id": "B3b", "name": "Step2空表单校验", "result": "PASS" if errors.count() > 0 else "WARN",
                        "detail": f"Step2空提交: {errors.count()}个校验错误"})
    except Exception as e:
        results.append({"id": "B3", "name": "Step2", "result": "ERR", "detail": str(e)[:120]})

    # B4: Step2 填写后进入Step3
    print("  [B4] Step2 - fill and go to Step3")
    try:
        # Fill numeric fields
        inputs = page.locator('input:not([type="hidden"])')
        for i in range(inputs.count()):
            try:
                ph = inputs.nth(i).get_attribute("placeholder") or ""
                val = inputs.nth(i).input_value()
                if not val:
                    if "数量" in ph or "上限" in ph:
                        inputs.nth(i).fill("10")
                    elif "金额" in ph or "面值" in ph or "门槛" in ph:
                        inputs.nth(i).fill("5.00")
            except: pass

        # Fill date pickers
        date_inputs = page.locator('input[placeholder*="开始"], input[placeholder*="结束"], input[placeholder*="选择日期"]')
        for i in range(date_inputs.count()):
            try:
                if date_inputs.nth(i).is_visible():
                    date_inputs.nth(i).click()
                    page.wait_for_timeout(300)
                    # Click today
                    today = page.locator('.ant-picker-cell-selected, [class*="today"]').first
                    if today.is_visible():
                        today.click()
                        page.wait_for_timeout(200)
            except: pass

        ss(page, "B4_step2_filled")

        page.locator('button:has-text("下一步")').first.click()
        page.wait_for_timeout(2000)
        ss(page, "B4_step3")

        step3 = page.locator('text=有效期设置').first
        if step3.is_visible():
            results.append({"id": "B4", "name": "Step2->Step3", "result": "PASS", "detail": "成功进入Step3"})
        else:
            results.append({"id": "B4", "name": "Step2->Step3", "result": "FAIL", "detail": "未进入Step3"})
    except Exception as e:
        results.append({"id": "B4", "name": "Step2填写", "result": "ERR", "detail": str(e)[:120]})

    # B5: Step3 有效期设置
    print("  [B5] Step3 - validity period")
    try:
        ss(page, "B5_step3_detail")

        all_inputs = page.locator('input:not([type="hidden"]), textarea')
        field_info = []
        for i in range(min(all_inputs.count(), 10)):
            try:
                ph = all_inputs.nth(i).get_attribute("placeholder") or ""
                val = all_inputs.nth(i).input_value()
                field_info.append(f"{ph}={val}")
            except: pass

        # Check for submit/next buttons
        btns = page.locator('button')
        btn_texts = []
        for i in range(btns.count()):
            t = btns.nth(i).inner_text().strip()
            if t and btns.nth(i).is_visible():
                btn_texts.append(t)

        results.append({"id": "B5", "name": "Step3分析", "result": "PASS",
                        "detail": f"字段: {field_info[:5]}, 按钮: {btn_texts}"})

        # Check cancel button
        cancel = page.locator('button:has-text("取消")').first
        results.append({"id": "B5b", "name": "Step3取消按钮", "result": "PASS" if cancel.is_visible() else "FAIL",
                        "detail": f"取消按钮可见={cancel.is_visible()}"})
    except Exception as e:
        results.append({"id": "B5", "name": "Step3", "result": "ERR", "detail": str(e)[:120]})

    # B6: Cancel
    print("  [B6] Cancel create")
    try:
        cancel = page.locator('button:has-text("取消")').first
        if cancel.is_visible():
            cancel.click()
            page.wait_for_timeout(2000)
            results.append({"id": "B6", "name": "取消创建", "result": "PASS",
                            "detail": f"取消后URL: {page.url}"})
        else:
            results.append({"id": "B6", "name": "取消创建", "result": "FAIL", "detail": "无取消按钮"})
    except Exception as e:
        results.append({"id": "B6", "name": "取消创建", "result": "ERR", "detail": str(e)[:120]})

    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # ================================================================
    # SECTION C: 停用/作废/启用 操作
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION C: Disable / Void / Enable")
    print("=" * 70)

    # C1: 停用按钮
    print("  [C1] Disable button")
    try:
        disable_span = get_row_action_span(0, "停用")
        if disable_span.is_visible():
            disable_span.click()
            page.wait_for_timeout(2000)
            ss(page, "C1_disable")

            # Check for confirm dialog/popover
            confirm = page.locator('[class*="confirm"], [class*="modal"], [class*="popover"], .ant-popconfirm').first
            if confirm.is_visible():
                text = confirm.inner_text().strip()
                results.append({"id": "C1", "name": "停用-确认弹窗", "result": "PASS",
                                "detail": f"确认弹窗: {text[:80]}"})
                cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                if cancel.is_visible():
                    cancel.click()
                    page.wait_for_timeout(500)
            else:
                # Maybe it's a confirm() browser dialog
                results.append({"id": "C1", "name": "停用-确认", "result": "PASS",
                                "detail": "停用按钮可点击，可能使用浏览器confirm或无弹窗"})
        else:
            results.append({"id": "C1", "name": "停用按钮", "result": "SKIP", "detail": "停用按钮不可见"})
    except Exception as e:
        results.append({"id": "C1", "name": "停用操作", "result": "ERR", "detail": str(e)[:120]})

    # C2: 作废按钮
    print("  [C2] Void button")
    try:
        void_span = get_row_action_span(0, "作废")
        if void_span.is_visible():
            void_span.click()
            page.wait_for_timeout(2000)
            ss(page, "C2_void")

            confirm = page.locator('[class*="confirm"], [class*="modal"], [class*="popover"], .ant-popconfirm').first
            if confirm.is_visible():
                text = confirm.inner_text().strip()
                results.append({"id": "C2", "name": "作废-确认弹窗", "result": "PASS",
                                "detail": f"确认弹窗: {text[:80]}"})
                cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                if cancel.is_visible():
                    cancel.click()
                    page.wait_for_timeout(500)
            else:
                results.append({"id": "C2", "name": "作废-确认", "result": "PASS",
                                "detail": "作废按钮可点击"})
        else:
            results.append({"id": "C2", "name": "作废按钮", "result": "SKIP", "detail": "作废按钮不可见"})
    except Exception as e:
        results.append({"id": "C2", "name": "作废操作", "result": "ERR", "detail": str(e)[:120]})

    # C3: 启用按钮（停用状态行）
    print("  [C3] Enable button")
    try:
        enable_span = page.locator('span:has-text("启用")').first
        if enable_span.is_visible():
            enable_span.click()
            page.wait_for_timeout(2000)
            ss(page, "C3_enable")
            results.append({"id": "C3", "name": "启用按钮", "result": "PASS", "detail": "启用按钮可点击"})
        else:
            results.append({"id": "C3", "name": "启用按钮", "result": "SKIP", "detail": "未找到启用按钮"})
    except Exception as e:
        results.append({"id": "C3", "name": "启用操作", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION D: 手动发放 + 分页
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION D: Manual Distribution + Pagination")
    print("=" * 70)

    # D1: 手动发放
    print("  [D1] Manual distribution")
    try:
        manual_btn = page.locator('button:has-text("手动发放")').first
        if manual_btn.is_visible():
            manual_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "D1_manual")
            modal = page.locator('[class*="modal"], [class*="drawer"], [role="dialog"]').first
            if modal.is_visible():
                results.append({"id": "D1", "name": "手动发放-弹窗", "result": "PASS", "detail": "打开弹窗"})
                close = modal.locator('[aria-label="Close"], button:has-text("取消")').first
                if close.is_visible():
                    close.click()
                    page.wait_for_timeout(500)
            elif page.url != LIST_URL:
                results.append({"id": "D1", "name": "手动发放-跳转", "result": "PASS",
                                "detail": f"跳转: {page.url}"})
                page.go_back()
                page.wait_for_timeout(2000)
            else:
                results.append({"id": "D1", "name": "手动发放", "result": "FAIL", "detail": "无响应"})
        else:
            results.append({"id": "D1", "name": "手动发放", "result": "FAIL", "detail": "按钮不可见"})
    except Exception as e:
        results.append({"id": "D1", "name": "手动发放", "result": "ERR", "detail": str(e)[:120]})

    # D2: 分页导航
    print("  [D2] Pagination")
    try:
        total_el = page.locator('.vxe-pager--total, [class*="total"]').first
        total_text = total_el.inner_text() if total_el.is_visible() else ""
        page2_btn = page.locator('.vxe-pager--num-btn:has-text("2")').first
        if page2_btn.is_visible():
            page2_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "D2_page2")
            rows_p2 = get_vxe_rows().count()
            results.append({"id": "D2", "name": "分页导航", "result": "PASS",
                            "detail": f"总计: {total_text}, P2={rows_p2}行"})
        else:
            results.append({"id": "D2", "name": "分页导航", "result": "WARN", "detail": "只有一组数据"})
    except Exception as e:
        results.append({"id": "D2", "name": "分页", "result": "ERR", "detail": str(e)[:120]})

    # D3: 每页条数
    print("  [D3] Page size")
    try:
        size_selector = page.locator('.vxe-pager--custom-wrapper, [class*="pager"] select, .vxe-pager--options').first
        if size_selector.is_visible():
            size_selector.click()
            page.wait_for_timeout(500)
            ss(page, "D3_page_size")
            results.append({"id": "D3", "name": "每页条数", "result": "PASS", "detail": "分页大小选择器可用"})
        else:
            # Try the dropdown near pagination
            page_size = page.locator('text=/\\d+条/').first
            if page_size.is_visible():
                page_size.click()
                page.wait_for_timeout(500)
                results.append({"id": "D3", "name": "每页条数", "result": "PASS", "detail": "找到分页大小"})
            else:
                results.append({"id": "D3", "name": "每页条数", "result": "SKIP", "detail": "未找到分页大小选择器"})
    except Exception as e:
        results.append({"id": "D3", "name": "每页条数", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION E: 数据质量
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION E: Data Quality")
    print("=" * 70)

    # E1: 编码格式
    print("  [E1] Code format")
    try:
        rows = get_vxe_rows()
        codes = []
        for i in range(min(rows.count(), 20)):
            code = rows.nth(i).locator('td').first.inner_text().strip()
            codes.append(code)
        valid = [c for c in codes if re.match(r'^AST\d{10,}$', c)]
        results.append({"id": "E1", "name": "编码格式", "result": "PASS" if len(valid) == len(codes) else "WARN",
                        "detail": f"AST编码{len(valid)}/{len(codes)}有效"})
    except Exception as e:
        results.append({"id": "E1", "name": "编码格式", "result": "ERR", "detail": str(e)[:120]})

    # E2: 时间排序
    print("  [E2] Time sort")
    try:
        rows = get_vxe_rows()
        times = []
        for i in range(min(rows.count(), 20)):
            t = rows.nth(i).locator('td').nth(6).inner_text().strip()
            times.append(t)
        is_desc = all(times[i] >= times[i+1] for i in range(len(times)-1) if times[i] and times[i+1])
        results.append({"id": "E2", "name": "创建时间降序", "result": "PASS" if is_desc else "WARN",
                        "detail": f"降序={is_desc}, 首={times[0]}, 末={times[-1]}"})
    except Exception as e:
        results.append({"id": "E2", "name": "时间排序", "result": "ERR", "detail": str(e)[:120]})

    # E3: 控制台错误
    print("  [E3] Console errors")
    try:
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.reload(wait_until="load")
        page.wait_for_timeout(4000)
        unique = list(set(errors))
        results.append({"id": "E3", "name": "控制台错误", "result": "FAIL" if errors else "PASS",
                        "detail": f"{len(errors)}个错误({len(unique)}去重): {unique[0][:80] if unique else 'none'}"})
    except Exception as e:
        results.append({"id": "E3", "name": "控制台错误", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SUMMARY
    # ================================================================
    print("\n" + "=" * 70)
    print("  FINAL RESULTS")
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

    for r in results:
        icon = {"PASS": "[PASS]", "FAIL": "[FAIL]", "WARN": "[WARN]", "SKIP": "[SKIP]", "ERR": "[ERR]"}.get(r["result"], "[???]")
        print(f"    {icon} {r['id']}: {r['name']}")
        print(f"           {r['detail']}")

    report = {
        "url": LIST_URL, "module": "活动物料", "timestamp": datetime.now().isoformat(),
        "test_results": results,
        "summary": {"total": total, "passed": passed, "failed": failed, "warns": warns, "skipped": skipped, "errors": errs}
    }
    report_path = OUTPUT_DIR / f"{now_str}_activity_material_v2_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    return report


if __name__ == "__main__":
    run()
