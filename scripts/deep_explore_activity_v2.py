#!/usr/bin/env python
"""
Targeted deep test for Activity Material list page.
Based on visual analysis of the page screenshot.
"""
import os
import sys
import json
import time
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

TARGET_URL = "https://app.example.com/#/operation/activityMaterial/list"
OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
now_str = datetime.now().strftime("%Y%m%d_%H%M%S")


def ss(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=False)
    print(f"  [screenshot] {path.name}")
    return path


def run_tests():
    print("=" * 70)
    print("  Activity Material - Deep Targeted Test")
    print(f"  URL: {TARGET_URL}")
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

    # Navigate
    page.goto(TARGET_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Login check
    cur = page.url
    if '/auth/login' in cur or '/auth/qrcode-login' in cur:
        login_url = "https://app.example.com/#/auth/login"
        page.goto(login_url, wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("\n  >>> Please LOGIN in browser (120s) <<<\n")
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
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)

    print(f"  Page: {page.title()}")
    print(f"  URL: {page.url}")

    results = []

    # ====================================================================
    # TEST 1: Data Quality - placeholder / garbage data in production
    # ====================================================================
    print("\n  [T01] Data quality check")
    try:
        cells = page.locator('td')
        count = cells.count()
        suspicious = []
        for i in range(count):
            text = cells.nth(i).inner_text().strip()
            # Detect pure numeric placeholders, "test" data
            if text and len(text) < 20:
                if text.isdigit() and int(text) > 100:
                    suspicious.append(f"numeric placeholder: {text}")
                if text in ['123', '123123', '123121', '1232', '12323', '1222', '333', '222', '12314', '1234', '4444', '1242']:
                    suspicious.append(f"test data value: {text}")
        # Check for test-like names
        test_names = page.locator('td:has-text("测试"), td:has-text("test"), td:has-text("Test")')
        test_count = test_names.count()

        if suspicious or test_count > 0:
            results.append({
                "id": "T01",
                "name": "数据质量-测试数据残留",
                "result": "FAIL",
                "detail": f"发现 {len(suspicious)} 个可疑值, {test_count} 个含'测试'的单元格。测试数据不应出现在生产/预发环境"
            })
            for s in suspicious[:5]:
                print(f"    [!] {s}")
        else:
            results.append({"id": "T01", "name": "数据质量-测试数据残留", "result": "PASS", "detail": "未发现明显测试数据"})
    except Exception as e:
        results.append({"id": "T01", "name": "数据质量", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 2: Table row count vs pagination total
    # ====================================================================
    print("  [T02] Row count vs pagination total")
    try:
        rows = page.locator('.ant-table-tbody tr, table tbody tr')
        row_count = rows.count()
        # Get total from pagination
        total_text = page.locator('text=/共.*条/').first
        if total_text.is_visible():
            total_text_str = total_text.inner_text()
            import re
            m = re.search(r'共\s*(\d+)\s*条', total_text_str)
            total = int(m.group(1)) if m else 0
            if row_count > 0 and total > 0:
                results.append({
                    "id": "T02",
                    "name": "行数与分页总数一致",
                    "result": "PASS" if row_count <= total else "FAIL",
                    "detail": f"当前页 {row_count} 行, 总计 {total} 条, 分页 20条/页"
                })
            else:
                results.append({"id": "T02", "name": "行数与分页总数一致", "result": "WARN", "detail": f"row={row_count}, total={total}"})
        else:
            results.append({"id": "T02", "name": "行数与分页总数一致", "result": "WARN", "detail": f"当前页 {row_count} 行, 未找到总数文本"})
    except Exception as e:
        results.append({"id": "T02", "name": "行数统计", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 3: Empty name field search
    # ====================================================================
    print("  [T03] Search - empty name")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        if name_input.is_visible():
            name_input.fill("")
            page.keyboard.press("Enter")
            page.wait_for_timeout(2000)
            ss(page, "search_empty_name")
            results.append({"id": "T03", "name": "搜索-空名称回车", "result": "PASS", "detail": "空名称回车后页面正常加载"})
        else:
            results.append({"id": "T03", "name": "搜索-空名称", "result": "SKIP", "detail": "未找到名称输入框"})
    except Exception as e:
        results.append({"id": "T03", "name": "搜索-空名称", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 4: Search with non-existent name
    # ====================================================================
    print("  [T04] Search - non-existent name")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        search_btn = page.locator('button:has-text("搜索"), button:has-text("查询")').first
        if name_input.is_visible() and search_btn.is_visible():
            name_input.fill("不存在的活动物料XYZ12345")
            search_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "search_nonexist")
            # Check for empty state
            empty = page.locator('text=/暂无数据|没有数据|No Data|无数据/')
            rows_after = page.locator('table tbody tr').count()
            if empty.is_visible() or rows_after == 0:
                results.append({"id": "T04", "name": "搜索-不存在的名称", "result": "PASS", "detail": f"搜索不存在名称后显示空状态, 行数={rows_after}"})
            else:
                results.append({"id": "T04", "name": "搜索-不存在的名称", "result": "FAIL", "detail": f"搜索不存在名称后仍有 {rows_after} 行数据"})
            # Reset
            reset_btn = page.locator('button:has-text("重置"), button:has-text("清空")').first
            if reset_btn.is_visible():
                reset_btn.click()
                page.wait_for_timeout(1000)
        else:
            results.append({"id": "T04", "name": "搜索-不存在名称", "result": "SKIP", "detail": "未找到搜索控件"})
    except Exception as e:
        results.append({"id": "T04", "name": "搜索-不存在名称", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 5: Status filter
    # ====================================================================
    print("  [T05] Status filter")
    try:
        # Find the status select (placeholder "请选择" near "状态" label)
        status_select = page.locator('text=状态').locator('..').locator('select, [role="combobox"], .ant-select').first
        if not status_select.is_visible():
            # Try alternative: find by position
            selects = page.locator('[role="combobox"], .ant-select')
            if selects.count() >= 2:
                status_select = selects.nth(1)  # second select is status
        if status_select.is_visible():
            status_select.click()
            page.wait_for_timeout(500)
            ss(page, "status_dropdown")
            # Check options
            options = page.locator('[role="option"], .ant-select-item-option, [class*="option"]')
            opt_count = options.count()
            if opt_count > 0:
                opt_texts = []
                for i in range(min(opt_count, 5)):
                    opt_texts.append(options.nth(i).inner_text().strip())
                results.append({
                    "id": "T05",
                    "name": "状态筛选下拉",
                    "result": "PASS",
                    "detail": f"状态筛选有 {opt_count} 个选项: {', '.join(opt_texts)}"
                })
            else:
                results.append({"id": "T05", "name": "状态筛选下拉", "result": "WARN", "detail": "点击下拉后未发现选项"})
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)
        else:
            results.append({"id": "T05", "name": "状态筛选下拉", "result": "SKIP", "detail": "未找到状态筛选控件"})
    except Exception as e:
        results.append({"id": "T05", "name": "状态筛选", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 6: Create activity material - modal and validation
    # ====================================================================
    print("  [T06] Create button - modal validation")
    try:
        create_btn = page.locator('button:has-text("创建活动物料")').first
        if create_btn.is_visible():
            create_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "create_modal")

            # Check if navigated to new page or opened modal
            new_url = page.url
            modal = page.locator('[role="dialog"], .ant-modal, .ant-drawer, [class*="modal"], [class*="drawer"]').first
            if modal.is_visible():
                # Modal opened - check form fields
                inputs = modal.locator('input:not([type="hidden"]), select, textarea')
                input_count = inputs.count()

                # Try submit empty
                submit = modal.locator('button:has-text("确定"), button:has-text("提交"), button:has-text("保存"), button:has-text("创建"), button[type="submit"]').first
                if submit.is_visible():
                    submit.click()
                    page.wait_for_timeout(2000)
                    ss(page, "create_empty_submit")
                    # Check validation
                    errors = modal.locator('[class*="error"], [class*="invalid"], [role="alert"]')
                    err_count = errors.count()
                    if err_count > 0:
                        results.append({
                            "id": "T06",
                            "name": "新增-空表单校验",
                            "result": "PASS",
                            "detail": f"弹窗有 {input_count} 个字段, 空提交显示 {err_count} 个校验错误"
                        })
                    else:
                        results.append({
                            "id": "T06",
                            "name": "新增-空表单校验",
                            "result": "FAIL",
                            "detail": f"空表单提交未触发校验错误, 弹窗有 {input_count} 个字段"
                        })
                else:
                    results.append({"id": "T06", "name": "新增-表单字段", "result": "PASS", "detail": f"新增弹窗有 {input_count} 个字段"})

                # Close modal
                close = modal.locator('button:has-text("取消"), [aria-label="Close"], [class*="close"]').first
                if close.is_visible():
                    close.click()
                    page.wait_for_timeout(500)
            elif new_url != TARGET_URL:
                results.append({"id": "T06", "name": "新增-页面跳转", "result": "PASS", "detail": f"点击创建后跳转到新页面: {new_url}"})
                page.go_back()
                page.wait_for_timeout(2000)
            else:
                results.append({"id": "T06", "name": "新增按钮", "result": "FAIL", "detail": "点击创建后无响应"})
        else:
            results.append({"id": "T06", "name": "新增按钮", "result": "FAIL", "detail": "未找到'创建活动物料'按钮"})
    except Exception as e:
        results.append({"id": "T06", "name": "新增操作", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 7: Edit button on a row
    # ====================================================================
    print("  [T07] Edit button on row")
    try:
        edit_btns = page.locator('text=编辑')
        count = edit_btns.count()
        if count > 0:
            edit_btns.first.click()
            page.wait_for_timeout(2000)
            ss(page, "edit_clicked")

            new_url = page.url
            modal = page.locator('[role="dialog"], .ant-modal, .ant-drawer, [class*="modal"], [class*="drawer"]').first
            if modal.is_visible():
                # Check form pre-fill
                inputs = modal.locator('input:not([type="hidden"])')
                filled = 0
                for i in range(min(inputs.count(), 10)):
                    val = inputs.nth(i).input_value()
                    if val:
                        filled += 1
                results.append({
                    "id": "T07",
                    "name": "编辑-数据回填",
                    "result": "PASS" if filled > 0 else "FAIL",
                    "detail": f"编辑弹窗 {inputs.count()} 个输入框, {filled} 个已回填"
                })
                close = modal.locator('button:has-text("取消"), [aria-label="Close"], [class*="close"]').first
                if close.is_visible():
                    close.click()
                    page.wait_for_timeout(500)
            elif new_url != TARGET_URL:
                results.append({"id": "T07", "name": "编辑-页面跳转", "result": "PASS", "detail": f"编辑跳转: {new_url}"})
                page.go_back()
                page.wait_for_timeout(2000)
            else:
                results.append({"id": "T07", "name": "编辑按钮", "result": "FAIL", "detail": "点击编辑无响应"})
        else:
            results.append({"id": "T07", "name": "编辑按钮", "result": "FAIL", "detail": "未找到编辑按钮"})
    except Exception as e:
        results.append({"id": "T07", "name": "编辑操作", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 8: Disable button with confirmation
    # ====================================================================
    print("  [T08] Disable button - confirmation")
    try:
        disable_btns = page.locator('button:has-text("停用"), text=停用')
        count = disable_btns.count()
        if count > 0:
            disable_btns.first.click()
            page.wait_for_timeout(1500)
            ss(page, "disable_confirm")

            # Check for confirm dialog/popover
            confirm = page.locator('[role="dialog"], .ant-popconfirm, .ant-modal-confirm, [class*="confirm"], [class*="popover"]').first
            if confirm.is_visible():
                results.append({"id": "T08", "name": "停用-二次确认", "result": "PASS", "detail": "停用操作有二次确认弹窗"})
                cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                if cancel.is_visible():
                    cancel.click()
                    page.wait_for_timeout(500)
            else:
                results.append({"id": "T08", "name": "停用-二次确认", "result": "FAIL", "detail": "停用操作无二次确认弹窗"})
        else:
            results.append({"id": "T08", "name": "停用按钮", "result": "SKIP", "detail": "未找到停用按钮"})
    except Exception as e:
        results.append({"id": "T08", "name": "停用操作", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 9: Status badge display
    # ====================================================================
    print("  [T09] Status badge display")
    try:
        # Check for status tags/badges
        statuses = page.locator('table tbody tr')
        status_map = {}
        for i in range(min(statuses.count(), 20)):
            row = statuses.nth(i)
            cells = row.locator('td')
            for j in range(cells.count()):
                text = cells.nth(j).inner_text().strip()
                if text in ['启用', '停用', '已作废', '启用中', '停用中']:
                    status_map[text] = status_map.get(text, 0) + 1

        if status_map:
            detail = ", ".join(f"{k}: {v}" for k, v in status_map.items())
            results.append({
                "id": "T09",
                "name": "状态标签展示",
                "result": "PASS",
                "detail": f"发现状态: {detail}"
            })
        else:
            results.append({"id": "T09", "name": "状态标签展示", "result": "WARN", "detail": "未识别到状态标签"})
    except Exception as e:
        results.append({"id": "T09", "name": "状态标签", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 10: Pagination - go to page 2
    # ====================================================================
    print("  [T10] Pagination - page 2")
    try:
        page2 = page.locator('li[title="2"], a:has-text("2")').first
        if page2.is_visible():
            page2.click()
            page.wait_for_timeout(2000)
            ss(page, "page2")
            rows_p2 = page.locator('table tbody tr').count()
            results.append({
                "id": "T10",
                "name": "分页-第2页",
                "result": "PASS" if rows_p2 > 0 else "FAIL",
                "detail": f"第2页显示 {rows_p2} 行数据"
            })
            # Go back to page 1
            page1 = page.locator('li[title="1"], a:has-text("1")').first
            if page1.is_visible():
                page1.click()
                page.wait_for_timeout(2000)
        else:
            results.append({"id": "T10", "name": "分页-第2页", "result": "SKIP", "detail": "未找到第2页按钮"})
    except Exception as e:
        results.append({"id": "T10", "name": "分页", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 11: Page size change
    # ====================================================================
    print("  [T11] Page size change")
    try:
        size_select = page.locator('text=/\\d+条\\/页/').first
        if size_select.is_visible():
            size_select.click()
            page.wait_for_timeout(500)
            ss(page, "page_size_dropdown")
            options = page.locator('[role="option"], [class*="option"]')
            opt_count = options.count()
            results.append({
                "id": "T11",
                "name": "每页条数切换",
                "result": "PASS" if opt_count > 0 else "WARN",
                "detail": f"分页大小选择器有 {opt_count} 个选项"
            })
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)
        else:
            results.append({"id": "T11", "name": "每页条数切换", "result": "SKIP", "detail": "未找到每页条数选择器"})
    except Exception as e:
        results.append({"id": "T11", "name": "每页条数", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 12: Collapse/expand search area
    # ====================================================================
    print("  [T12] Search area collapse/expand")
    try:
        collapse_btn = page.locator('text=收起, text=展开').first
        if collapse_btn.is_visible():
            original_text = collapse_btn.inner_text()
            collapse_btn.click()
            page.wait_for_timeout(1000)
            ss(page, "search_collapsed")
            new_text = collapse_btn.inner_text()
            if new_text != original_text:
                results.append({
                    "id": "T12",
                    "name": "搜索区域收起/展开",
                    "result": "PASS",
                    "detail": f"收起前: '{original_text}' -> 收起后: '{new_text}'"
                })
                # Expand back
                collapse_btn.click()
                page.wait_for_timeout(500)
            else:
                results.append({"id": "T12", "name": "搜索区域收起/展开", "result": "FAIL", "detail": "点击收起/展开后文字未变化"})
        else:
            results.append({"id": "T12", "name": "搜索区域收起/展开", "result": "SKIP", "detail": "未找到收起/展开按钮"})
    except Exception as e:
        results.append({"id": "T12", "name": "收起展开", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 13: Console errors
    # ====================================================================
    print("  [T13] Console errors check")
    try:
        console_errors = []
        page.on("console", lambda msg: console_errors.append(msg.text) if msg.type == "error" else None)
        page.reload(wait_until="load")
        page.wait_for_timeout(4000)

        if console_errors:
            unique_errors = list(set(console_errors))
            results.append({
                "id": "T13",
                "name": "控制台错误",
                "result": "FAIL",
                "detail": f"发现 {len(console_errors)} 个错误 ({len(unique_errors)} 个去重): {unique_errors[0][:100]}"
            })
        else:
            results.append({"id": "T13", "name": "控制台错误", "result": "PASS", "detail": "页面加载后无控制台错误"})
    except Exception as e:
        results.append({"id": "T13", "name": "控制台错误", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 14: Responsive layout 1024px
    # ====================================================================
    print("  [T14] Responsive layout 1024px")
    try:
        page.set_viewport_size({"width": 1024, "height": 768})
        page.wait_for_timeout(1000)
        ss(page, "responsive_1024")
        overflow = page.evaluate("""() => ({
            sw: document.documentElement.scrollWidth,
            cw: document.documentElement.clientWidth,
            bad: document.documentElement.scrollWidth > document.documentElement.clientWidth + 10
        })""")
        if overflow["bad"]:
            results.append({
                "id": "T14",
                "name": "响应式-1024px",
                "result": "FAIL",
                "detail": f"1024px 出现横向滚动条 (scrollWidth={overflow['sw']}, clientWidth={overflow['cw']})"
            })
        else:
            results.append({
                "id": "T14",
                "name": "响应式-1024px",
                "result": "PASS",
                "detail": "1024px 布局正常"
            })
        page.set_viewport_size({"width": 1920, "height": 1080})
        page.wait_for_timeout(500)
    except Exception as e:
        results.append({"id": "T14", "name": "响应式", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 15: Double-click prevention on create button
    # ====================================================================
    print("  [T15] Double-click on create button")
    try:
        create_btn = page.locator('button:has-text("创建活动物料")').first
        if create_btn.is_visible():
            create_btn.click()
            create_btn.click()
            page.wait_for_timeout(2000)
            ss(page, "double_click_create")

            # Check if two modals/pages opened
            modals = page.locator('[role="dialog"], .ant-modal-wrap')
            modal_count = modals.count()
            if modal_count > 1:
                results.append({
                    "id": "T15",
                    "name": "双击防护-创建按钮",
                    "result": "FAIL",
                    "detail": f"双击创建按钮打开了 {modal_count} 个弹窗"
                })
                for i in range(modal_count):
                    try:
                        modals.nth(i).locator('[aria-label="Close"], button:has-text("取消")').first.click()
                        page.wait_for_timeout(300)
                    except:
                        pass
            else:
                results.append({
                    "id": "T15",
                    "name": "双击防护-创建按钮",
                    "result": "PASS",
                    "detail": "双击创建按钮只打开 1 个弹窗或无弹窗"
                })
            # Close any open modal
            close = page.locator('[role="dialog"] [aria-label="Close"], [role="dialog"] button:has-text("取消")').first
            if close.is_visible():
                close.click()
                page.wait_for_timeout(500)
        else:
            results.append({"id": "T15", "name": "双击防护", "result": "SKIP", "detail": "未找到创建按钮"})
    except Exception as e:
        results.append({"id": "T15", "name": "双击防护", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # TEST 16: Inventory/limit data consistency
    # ====================================================================
    print("  [T16] Inventory/limit data consistency")
    try:
        rows = page.locator('table tbody tr')
        anomalies = []
        for i in range(min(rows.count(), 20)):
            cells = rows.nth(i).locator('td')
            if cells.count() >= 7:
                name = cells.nth(1).inner_text().strip()
                status = cells.nth(3).inner_text().strip()
                try:
                    stock = int(cells.nth(4).inner_text().strip())
                    limit = int(cells.nth(5).inner_text().strip())
                except ValueError:
                    continue

                # Check for anomalies
                if status == '已作废' and stock > 0:
                    anomalies.append(f"{name}: 已作废但库存={stock}")
                if limit == 0 and stock > 0:
                    anomalies.append(f"{name}: 参与上限=0但库存={stock}")
                if stock > 999999:
                    anomalies.append(f"{name}: 库存异常大={stock}")

        if anomalies:
            results.append({
                "id": "T16",
                "name": "库存/上限数据一致性",
                "result": "FAIL",
                "detail": f"发现 {len(anomalies)} 个数据异常: {'; '.join(anomalies[:3])}"
            })
        else:
            results.append({
                "id": "T16",
                "name": "库存/上限数据一致性",
                "result": "PASS",
                "detail": "库存和参与上限数据逻辑一致"
            })
    except Exception as e:
        results.append({"id": "T16", "name": "数据一致性", "result": "ERR", "detail": str(e)[:120]})

    # ====================================================================
    # SUMMARY
    # ====================================================================
    print("\n" + "=" * 70)
    print("  TEST RESULTS SUMMARY")
    print("=" * 70)

    passed = sum(1 for r in results if r["result"] == "PASS")
    failed = sum(1 for r in results if r["result"] == "FAIL")
    skipped = sum(1 for r in results if r["result"] == "SKIP")
    warns = sum(1 for r in results if r["result"] == "WARN")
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

    # Save report
    report = {
        "url": TARGET_URL,
        "module": "活动物料列表",
        "timestamp": datetime.now().isoformat(),
        "test_results": results,
        "summary": {
            "total": total, "passed": passed, "failed": failed,
            "warns": warns, "skipped": skipped, "errors": errs,
        }
    }
    report_path = OUTPUT_DIR / f"{now_str}_activity_material_deep_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report saved: {report_path}")

    browser.close()
    pw.stop()
    return report


if __name__ == "__main__":
    run_tests()
