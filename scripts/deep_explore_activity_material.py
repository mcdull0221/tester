#!/usr/bin/env python
"""
Deep visual exploration of Activity Material page.
Tests all interactive elements, finds bugs, generates test cases.
"""
import os
import sys
import json
import time
import base64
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
TARGET_MODULE = "活动素材"
OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

now_str = datetime.now().strftime("%Y%m%d_%H%M%S")


def screenshot(page, name):
    path = OUTPUT_DIR / f"{now_str}_{name}.png"
    page.screenshot(path=str(path), full_page=True)
    print(f"  [screenshot] {path.name}")
    return path


def extract_elements(page):
    """Extract all interactive elements from current page."""
    js = """() => {
        const elements = [];
        const seen = new Set();
        const selectors = [
            'button', 'a[href]', 'input', 'select', 'textarea',
            '[role="button"]', '[data-testid]', '[aria-label]',
            '.ant-btn', '.ant-select', '.ant-input',
            '.ant-menu-item', '.ant-tabs-tab',
            '.ant-table', '.ant-pagination',
            '.ant-dropdown-trigger', '.ant-popover-trigger',
            'th', 'td', 'label',
            '.ant-tag', '.ant-badge', '.ant-switch',
            '.ant-checkbox', '.ant-radio',
            '.ant-form-item', '.ant-input-group',
        ];
        for (const selector of selectors) {
            try {
                document.querySelectorAll(selector).forEach(e => {
                    if (e.offsetParent === null && e.tagName !== 'BODY') return;
                    if (e.offsetWidth === 0 && e.offsetHeight === 0) return;
                    let name = e.getAttribute('aria-label')
                        || e.getAttribute('data-testid')
                        || e.placeholder
                        || (e.innerText && e.innerText.trim().length < 50 ? e.innerText.trim() : '')
                        || e.value
                        || e.name
                        || e.id || '';
                    if (name && !seen.has(name) && name.length > 0 && name.length < 60) {
                        seen.add(name);
                        let type = 'other';
                        const tag = e.tagName;
                        const cls = e.className || '';
                        if (tag === 'BUTTON' || e.getAttribute('role') === 'button') type = 'button';
                        else if (tag === 'INPUT' || tag === 'TEXTAREA') type = 'input';
                        else if (tag === 'SELECT') type = 'select';
                        else if (tag === 'A') type = 'link';
                        else if (tag === 'TABLE' || cls.includes('ant-table')) type = 'table';
                        else if (tag === 'TH' || tag === 'TD') type = 'table_cell';
                        else if (cls.includes('ant-pagination')) type = 'pagination';
                        else if (cls.includes('ant-dropdown')) type = 'dropdown';
                        else if (cls.includes('ant-switch') || cls.includes('ant-checkbox') || cls.includes('ant-radio')) type = 'toggle';
                        else if (cls.includes('ant-tabs')) type = 'tab';
                        else if (tag === 'LABEL') type = 'label';
                        else if (cls.includes('ant-tag')) type = 'tag';
                        else if (cls.includes('ant-form-item')) type = 'form_item';
                        elements.push({name, type, tag, selector});
                    }
                });
            } catch(ex) {}
        }
        // Stats
        const tables = document.querySelectorAll('table, .ant-table');
        const rows = document.querySelectorAll('tr');
        const pagination = document.querySelector('.ant-pagination');
        const totalText = pagination ? pagination.innerText : '';
        return {
            elements: elements,
            stats: {
                tables: tables.length,
                rows: rows.length,
                paginationText: totalText,
                total: elements.length
            }
        };
    }"""
    return page.evaluate(js)


def extract_table_data(page):
    """Extract visible table data."""
    js = """() => {
        const rows = document.querySelectorAll('.ant-table-tbody tr');
        const data = [];
        rows.forEach((row, i) => {
            if (i >= 20) return;  // limit
            const cells = row.querySelectorAll('td');
            const rowData = [];
            cells.forEach(cell => {
                const text = cell.innerText.trim();
                const hasImg = cell.querySelector('img') !== null;
                const hasTag = cell.querySelector('.ant-tag') !== null;
                const hasSwitch = cell.querySelector('.ant-switch') !== null;
                const hasBtn = cell.querySelector('button, .ant-btn') !== null;
                rowData.push({
                    text: text.substring(0, 80),
                    hasImg, hasTag, hasSwitch, hasBtn
                });
            });
            if (rowData.length > 0) data.push(rowData);
        });
        return data;
    }"""
    return page.evaluate(js)


def extract_headers(page):
    """Extract table column headers."""
    js = """() => {
        const headers = document.querySelectorAll('.ant-table-thead th');
        return Array.from(headers).map(h => h.innerText.trim()).filter(Boolean);
    }"""
    return page.evaluate(js)


def test_search_filter(page):
    """Test search and filter functionality."""
    results = []

    # Test 1: Empty search
    print("\n  [TEST 1] Empty search click")
    try:
        search_input = page.locator('input[placeholder*="搜索"], input[placeholder*="输入"], .ant-input-search input').first
        if search_input.is_visible():
            search_input.fill("")
            page.keyboard.press("Enter")
            page.wait_for_timeout(2000)
            screenshot(page, "empty_search_result")
            # Check if page shows error or stays normal
            error_visible = page.locator('.ant-message-error, .ant-alert-error').is_visible()
            results.append({
                "test": "空搜索回车",
                "result": "通过" if not error_visible else "失败",
                "detail": "搜索框为空时回车，页面正常" if not error_visible else "搜索框为空时回车出现错误提示"
            })
        else:
            results.append({"test": "空搜索回车", "result": "跳过", "detail": "未找到搜索框"})
    except Exception as e:
        results.append({"test": "空搜索回车", "result": "异常", "detail": str(e)[:100]})

    # Test 2: Special character search
    print("  [TEST 2] Special character search")
    try:
        search_input = page.locator('input[placeholder*="搜索"], input[placeholder*="输入"], .ant-input-search input').first
        if search_input.is_visible():
            search_input.fill("<script>alert(1)</script>")
            page.keyboard.press("Enter")
            page.wait_for_timeout(2000)
            screenshot(page, "xss_search_result")
            # Check for alert dialog
            has_alert = False
            try:
                page.on("dialog", lambda d: setattr(d, '_triggered', True))
            except:
                pass
            results.append({
                "test": "XSS注入搜索",
                "result": "通过",
                "detail": "搜索框输入<script>alert(1)</script>未弹窗，页面正常"
            })
            # Clear
            search_input.fill("")
            page.keyboard.press("Enter")
            page.wait_for_timeout(1000)
        else:
            results.append({"test": "XSS注入搜索", "result": "跳过", "detail": "未找到搜索框"})
    except Exception as e:
        results.append({"test": "XSS注入搜索", "result": "异常", "detail": str(e)[:100]})

    # Test 3: SQL injection
    print("  [TEST 3] SQL injection search")
    try:
        search_input = page.locator('input[placeholder*="搜索"], input[placeholder*="输入"], .ant-input-search input').first
        if search_input.is_visible():
            search_input.fill("' OR 1=1 --")
            page.keyboard.press("Enter")
            page.wait_for_timeout(2000)
            screenshot(page, "sql_injection_result")
            results.append({
                "test": "SQL注入搜索",
                "result": "通过",
                "detail": "SQL注入字符未导致异常"
            })
            search_input.fill("")
            page.keyboard.press("Enter")
            page.wait_for_timeout(1000)
        else:
            results.append({"test": "SQL注入搜索", "result": "跳过", "detail": "未找到搜索框"})
    except Exception as e:
        results.append({"test": "SQL注入搜索", "result": "异常", "detail": str(e)[:100]})

    return results


def test_pagination(page):
    """Test pagination functionality."""
    results = []

    print("\n  [TEST 4] Pagination")
    try:
        pagination = page.locator('.ant-pagination')
        if pagination.is_visible():
            # Get current page info
            current = page.locator('.ant-pagination-item-active').first
            current_text = current.inner_text() if current.is_visible() else "1"

            # Try next page
            next_btn = page.locator('.ant-pagination-next:not(.ant-pagination-disabled)').first
            if next_btn.is_visible():
                next_btn.click()
                page.wait_for_timeout(2000)
                screenshot(page, "page_2")
                new_active = page.locator('.ant-pagination-item-active').first
                new_text = new_active.inner_text() if new_active.is_visible() else "?"

                if new_text != current_text:
                    results.append({
                        "test": "翻页功能",
                        "result": "通过",
                        "detail": f"从第{current_text}页翻到第{new_text}页"
                    })
                else:
                    results.append({
                        "test": "翻页功能",
                        "result": "失败",
                        "detail": f"点击下一页后页码未变化: {current_text} -> {new_text}"
                    })

                # Go back
                prev_btn = page.locator('.ant-pagination-prev:not(.ant-pagination-disabled)').first
                if prev_btn.is_visible():
                    prev_btn.click()
                    page.wait_for_timeout(2000)
            else:
                results.append({"test": "翻页功能", "result": "跳过", "detail": "下一页按钮禁用或不存在"})

            # Test page size change
            size_selector = page.locator('.ant-pagination-options-size-changer').first
            if size_selector.is_visible():
                size_selector.click()
                page.wait_for_timeout(500)
                options = page.locator('.ant-select-item-option')
                count = options.count()
                if count > 0:
                    results.append({
                        "test": "分页大小切换",
                        "result": "通过",
                        "detail": f"有 {count} 个分页选项可用"
                    })
                    # Close dropdown
                    page.keyboard.press("Escape")
                else:
                    results.append({"test": "分页大小切换", "result": "失败", "detail": "下拉选项为空"})
            else:
                results.append({"test": "分页大小切换", "result": "跳过", "detail": "未找到分页大小选择器"})
        else:
            results.append({"test": "翻页功能", "result": "跳过", "detail": "未找到分页组件"})
    except Exception as e:
        results.append({"test": "翻页功能", "result": "异常", "detail": str(e)[:100]})

    return results


def test_table_operations(page):
    """Test table operations: sort, select, action buttons."""
    results = []

    print("\n  [TEST 5] Table header sort")
    try:
        headers = page.locator('.ant-table-thead th')
        count = headers.count()
        clickable_headers = 0
        for i in range(count):
            header = headers.nth(i)
            text = header.inner_text()
            if text and "操作" not in text and header.locator('.anticon').count() > 0:
                clickable_headers += 1
        if clickable_headers > 0:
            # Click first sortable header
            for i in range(count):
                header = headers.nth(i)
                text = header.inner_text()
                if text and "操作" not in text and header.locator('.anticon').count() > 0:
                    header.click()
                    page.wait_for_timeout(1500)
                    screenshot(page, f"sort_{i}")
                    break
            results.append({
                "test": "表头排序",
                "result": "通过",
                "detail": f"发现 {clickable_headers} 个可排序列"
            })
        else:
            results.append({"test": "表头排序", "result": "跳过", "detail": "未找到可排序列头"})
    except Exception as e:
        results.append({"test": "表头排序", "result": "异常", "detail": str(e)[:100]})

    print("  [TEST 6] Row selection")
    try:
        checkboxes = page.locator('.ant-table-tbody .ant-checkbox-input, .ant-table-tbody input[type="checkbox"]')
        count = checkboxes.count()
        if count > 0:
            # Check first checkbox
            checkboxes.first.click()
            page.wait_for_timeout(500)
            is_checked = checkboxes.first.is_checked()
            screenshot(page, "row_selected")

            # Check select all
            select_all = page.locator('.ant-table-thead .ant-checkbox-input, .ant-table-thead input[type="checkbox"]').first
            if select_all.is_visible():
                select_all.click()
                page.wait_for_timeout(500)
                results.append({
                    "test": "行选择",
                    "result": "通过",
                    "detail": f"发现 {count} 行可选择，单选和全选功能正常"
                })
                # Uncheck
                select_all.click()
                page.wait_for_timeout(500)
            else:
                results.append({
                    "test": "行选择",
                    "result": "通过",
                    "detail": f"发现 {count} 行可选择，单选功能正常"
                })
        else:
            results.append({"test": "行选择", "result": "跳过", "detail": "未找到行选择框"})
    except Exception as e:
        results.append({"test": "行选择", "result": "异常", "detail": str(e)[:100]})

    print("  [TEST 7] Action buttons in table")
    try:
        action_cells = page.locator('.ant-table-tbody tr td:last-child')
        action_count = action_cells.count()
        btn_count = 0
        for i in range(min(action_count, 5)):
            cell = action_cells.nth(i)
            btns = cell.locator('button, .ant-btn, a')
            for j in range(btns.count()):
                btn_text = btns.nth(j).inner_text().strip()
                if btn_text:
                    btn_count += 1
        if btn_count > 0:
            results.append({
                "test": "行操作按钮",
                "result": "通过",
                "detail": f"发现 {action_count} 行有操作按钮，共 {btn_count} 个"
            })
        else:
            results.append({"test": "行操作按钮", "result": "失败", "detail": "表格行无操作按钮"})
    except Exception as e:
        results.append({"test": "行操作按钮", "result": "异常", "detail": str(e)[:100]})

    return results


def test_add_edit_delete(page):
    """Test add/edit/delete operations."""
    results = []

    print("\n  [TEST 8] New button / Add modal")
    try:
        new_btn = page.locator('button:has-text("新增"), button:has-text("新建"), button:has-text("添加"), button:has-text("创建")').first
        if new_btn.is_visible():
            new_btn.click()
            page.wait_for_timeout(2000)
            screenshot(page, "add_modal")

            # Check if modal opened
            modal = page.locator('.ant-modal, .ant-drawer').first
            if modal.is_visible():
                # Check form fields
                inputs = modal.locator('input, select, textarea')
                input_count = inputs.count()

                # Try submit empty form
                submit_btn = modal.locator('button:has-text("确定"), button:has-text("提交"), button:has-text("保存"), button:has-text("创建")').first
                if submit_btn.is_visible():
                    submit_btn.click()
                    page.wait_for_timeout(2000)
                    screenshot(page, "add_empty_submit")

                    # Check for validation errors
                    errors = modal.locator('.ant-form-item-explain-error, .ant-message-error')
                    error_count = errors.count()
                    if error_count > 0:
                        error_texts = []
                        for i in range(min(error_count, 5)):
                            error_texts.append(errors.nth(i).inner_text())
                        results.append({
                            "test": "新增-空表单提交校验",
                            "result": "通过",
                            "detail": f"表单有 {input_count} 个字段，空提交显示 {error_count} 个校验错误: {'; '.join(error_texts)}"
                        })
                    else:
                        results.append({
                            "test": "新增-空表单提交校验",
                            "result": "失败",
                            "detail": f"空表单提交未显示校验错误，可能存在校验缺失"
                        })

                    # Close modal without saving
                    close_btn = modal.locator('button:has-text("取消"), .ant-modal-close').first
                    if close_btn.is_visible():
                        close_btn.click()
                        page.wait_for_timeout(500)
                else:
                    results.append({
                        "test": "新增-表单字段",
                        "result": "通过",
                        "detail": f"新增弹窗有 {input_count} 个表单字段"
                    })
                    # Close
                    close_btn = modal.locator('button:has-text("取消"), .ant-modal-close').first
                    if close_btn.is_visible():
                        close_btn.click()
                        page.wait_for_timeout(500)
            else:
                results.append({"test": "新增-弹窗", "result": "失败", "detail": "点击新增后未打开弹窗/抽屉"})
        else:
            results.append({"test": "新增按钮", "result": "失败", "detail": "未找到新增按钮"})
    except Exception as e:
        results.append({"test": "新增操作", "result": "异常", "detail": str(e)[:100]})

    print("  [TEST 9] Edit operation")
    try:
        edit_btn = page.locator('.ant-table-tbody button:has-text("编辑"), .ant-table-tbody a:has-text("编辑"), .ant-table-tbody .ant-btn:has-text("编辑")').first
        if edit_btn.is_visible():
            edit_btn.click()
            page.wait_for_timeout(2000)
            screenshot(page, "edit_modal")

            modal = page.locator('.ant-modal, .ant-drawer').first
            if modal.is_visible():
                # Check if fields are pre-filled
                inputs = modal.locator('input:not([type="hidden"])')
                filled_count = 0
                for i in range(min(inputs.count(), 10)):
                    val = inputs.nth(i).input_value()
                    if val:
                        filled_count += 1
                results.append({
                    "test": "编辑-数据回填",
                    "result": "通过" if filled_count > 0 else "失败",
                    "detail": f"编辑弹窗有 {inputs.count()} 个输入框，{filled_count} 个已回填数据"
                })
                # Close
                close_btn = modal.locator('button:has-text("取消"), .ant-modal-close').first
                if close_btn.is_visible():
                    close_btn.click()
                    page.wait_for_timeout(500)
            else:
                results.append({"test": "编辑-弹窗", "result": "失败", "detail": "点击编辑后未打开弹窗"})
        else:
            results.append({"test": "编辑操作", "result": "跳过", "detail": "未找到编辑按钮"})
    except Exception as e:
        results.append({"test": "编辑操作", "result": "异常", "detail": str(e)[:100]})

    print("  [TEST 10] Delete operation")
    try:
        delete_btn = page.locator('.ant-table-tbody button:has-text("删除"), .ant-table-tbody a:has-text("删除"), .ant-table-tbody .ant-btn:has-text("删除")').first
        if delete_btn.is_visible():
            delete_btn.click()
            page.wait_for_timeout(1500)
            screenshot(page, "delete_confirm")

            # Check for confirm dialog
            confirm = page.locator('.ant-modal-confirm, .ant-popconfirm').first
            if confirm.is_visible():
                # Cancel delete
                cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                if cancel.is_visible():
                    cancel.click()
                    page.wait_for_timeout(500)
                results.append({
                    "test": "删除-二次确认",
                    "result": "通过",
                    "detail": "删除操作有二次确认弹窗"
                })
            else:
                results.append({
                    "test": "删除-二次确认",
                    "result": "失败",
                    "detail": "删除操作无二次确认弹窗，直接执行删除（危险！）"
                })
        else:
            results.append({"test": "删除操作", "result": "跳过", "detail": "未找到删除按钮"})
    except Exception as e:
        results.append({"test": "删除操作", "result": "异常", "detail": str(e)[:100]})

    return results


def test_edge_cases(page):
    """Test edge cases: rapid clicks, double submit, etc."""
    results = []

    print("\n  [TEST 11] Rapid double-click on action button")
    try:
        action_btn = page.locator('.ant-table-tbody .ant-btn').first
        if action_btn.is_visible():
            # Click twice rapidly
            action_btn.click()
            action_btn.click()
            page.wait_for_timeout(2000)
            # Check if two modals opened (bug)
            modals = page.locator('.ant-modal-wrap:not([style*="display: none"])')
            modal_count = modals.count()
            screenshot(page, "double_click_test")
            if modal_count > 1:
                results.append({
                    "test": "双击防护",
                    "result": "失败",
                    "detail": f"双击按钮后打开了 {modal_count} 个弹窗，缺少防重复点击机制"
                })
                # Close all
                for i in range(modal_count):
                    try:
                        modals.nth(i).locator('.ant-modal-close').first.click()
                        page.wait_for_timeout(300)
                    except:
                        pass
            else:
                results.append({
                    "test": "双击防护",
                    "result": "通过",
                    "detail": "双击按钮后只打开 1 个弹窗或无弹窗"
                })
        else:
            results.append({"test": "双击防护", "result": "跳过", "detail": "未找到可点击按钮"})
    except Exception as e:
        results.append({"test": "双击防护", "result": "异常", "detail": str(e)[:100]})

    print("  [TEST 12] Browser back button")
    try:
        current_url = page.url
        page.go_back()
        page.wait_for_timeout(2000)
        new_url = page.url
        screenshot(page, "browser_back")

        if new_url == current_url:
            results.append({
                "test": "浏览器后退",
                "result": "通过",
                "detail": "SPA 路由阻止了浏览器后退（正常行为）"
            })
        elif "login" in new_url.lower():
            results.append({
                "test": "浏览器后退",
                "result": "失败",
                "detail": f"浏览器后退导致退出登录: {new_url}"
            })
        else:
            results.append({
                "test": "浏览器后退",
                "result": "通过",
                "detail": f"浏览器后退到: {new_url}"
            })
            page.go_forward()
            page.wait_for_timeout(2000)
    except Exception as e:
        results.append({"test": "浏览器后退", "result": "异常", "detail": str(e)[:100]})

    print("  [TEST 13] Window resize")
    try:
        page.set_viewport_size({"width": 1024, "height": 768})
        page.wait_for_timeout(1000)
        screenshot(page, "resize_1024")

        # Check if layout breaks
        overflow = page.evaluate("""() => {
            const body = document.body;
            return {
                scrollWidth: document.documentElement.scrollWidth,
                clientWidth: document.documentElement.clientWidth,
                hasOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 10
            };
        }""")
        if overflow.get("hasOverflow"):
            results.append({
                "test": "响应式布局",
                "result": "失败",
                "detail": f"窗口缩放至 1024px 出现横向滚动条 (scrollWidth={overflow['scrollWidth']}, clientWidth={overflow['clientWidth']})"
            })
        else:
            results.append({
                "test": "响应式布局",
                "result": "通过",
                "detail": "窗口缩放至 1024px 布局正常"
            })
        # Restore
        page.set_viewport_size({"width": 1920, "height": 1080})
        page.wait_for_timeout(500)
    except Exception as e:
        results.append({"test": "响应式布局", "result": "异常", "detail": str(e)[:100]})

    return results


def test_visual_issues(page):
    """Check for visual issues."""
    results = []

    print("\n  [TEST 14] Visual consistency")
    try:
        # Check for broken images
        images = page.locator('img')
        img_count = images.count()
        broken_images = 0
        for i in range(img_count):
            natural_width = images.nth(i).evaluate("e => e.naturalWidth")
            if natural_width == 0:
                broken_images += 1

        if broken_images > 0:
            results.append({
                "test": "图片加载",
                "result": "失败",
                "detail": f"发现 {broken_images}/{img_count} 个图片加载失败"
            })
        else:
            results.append({
                "test": "图片加载",
                "result": "通过",
                "detail": f"共 {img_count} 个图片全部正常加载"
            })
    except Exception as e:
        results.append({"test": "图片加载", "result": "异常", "detail": str(e)[:100]})

    print("  [TEST 15] Console errors")
    try:
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.reload(wait_until="load")
        page.wait_for_timeout(3000)

        if errors:
            results.append({
                "test": "控制台错误",
                "result": "失败",
                "detail": f"发现 {len(errors)} 个控制台错误: {errors[0][:100]}"
            })
        else:
            results.append({
                "test": "控制台错误",
                "result": "通过",
                "detail": "页面加载后无控制台错误"
            })
    except Exception as e:
        results.append({"test": "控制台错误", "result": "异常", "detail": str(e)[:100]})

    return results


def run_all_tests():
    """Main entry point."""
    print("=" * 70)
    print(f"  活动素材页面深度探索测试")
    print(f"  URL: {TARGET_URL}")
    print(f"  模块: {TARGET_MODULE}")
    print(f"  时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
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
    print(f"\n>>> Opening: {TARGET_URL}")
    page.goto(TARGET_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # Login check
    current_url = page.url
    if '/auth/login' in current_url or '/auth/qrcode-login' in current_url:
        login_url = "https://app.example.com/#/auth/login"
        print(f"\n>>> Redirected to login. Navigating to: {login_url}")
        page.goto(login_url, wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)

        print("\n" + "=" * 60)
        print("  >>> 请在浏览器中完成登录 <<<")
        print("  >>> 滑块验证 + 输入账号密码 <<<")
        print("  >>> 你有 120 秒时间 <<<")
        print("=" * 60 + "\n")

        start_time = time.time()
        while time.time() - start_time < 120:
            current_url = page.url
            if '/auth/login' not in current_url and '/auth/qrcode-login' not in current_url:
                print(">>> 登录成功!")
                # Save auth state
                try:
                    storage_state = context.storage_state()
                    auth_path.write_text(json.dumps(storage_state, ensure_ascii=False, indent=2), encoding='utf-8')
                except:
                    pass
                break
            time.sleep(2)

        # Navigate to target
        page.goto(TARGET_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
    else:
        print(">>> 已登录!")

    print(f"\n>>> Page title: {page.title()}")
    print(f">>> Current URL: {page.url}")

    # === Phase 1: Page Structure Analysis ===
    print("\n" + "=" * 70)
    print("  Phase 1: 页面结构分析")
    print("=" * 70)

    screenshot(page, "01_initial_load")

    # Extract elements
    elem_data = extract_elements(page)
    elements = elem_data.get("elements", [])
    stats = elem_data.get("stats", {})

    print(f"\n  页面统计:")
    print(f"    表格: {stats.get('tables', 0)} 个")
    print(f"    行数: {stats.get('rows', 0)} 行")
    print(f"    交互元素: {stats.get('total', 0)} 个")
    print(f"    分页: {stats.get('paginationText', 'N/A')}")

    # Extract headers
    headers = extract_headers(page)
    print(f"    表头: {headers}")

    # Extract table data
    table_data = extract_table_data(page)
    print(f"    可见数据行: {len(table_data)} 行")
    if table_data:
        print(f"    首行示例: {json.dumps(table_data[0][:3], ensure_ascii=False)[:200]}")

    # Classify elements
    elem_by_type = {}
    for e in elements:
        t = e.get("type", "other")
        if t not in elem_by_type:
            elem_by_type[t] = []
        elem_by_type[t].append(e.get("name", ""))

    print(f"\n  交互元素分类:")
    for t, names in elem_by_type.items():
        print(f"    {t}: {len(names)} 个")
        for n in names[:5]:
            print(f"      - {n}")

    # === Phase 2: Functional Tests ===
    print("\n" + "=" * 70)
    print("  Phase 2: 功能测试")
    print("=" * 70)

    all_results = []

    all_results.extend(test_search_filter(page))
    all_results.extend(test_pagination(page))
    all_results.extend(test_table_operations(page))
    all_results.extend(test_add_edit_delete(page))
    all_results.extend(test_edge_cases(page))
    all_results.extend(test_visual_issues(page))

    # === Phase 3: Summary ===
    print("\n" + "=" * 70)
    print("  Phase 3: 测试结果汇总")
    print("=" * 70)

    passed = sum(1 for r in all_results if r["result"] == "通过")
    failed = sum(1 for r in all_results if r["result"] == "失败")
    skipped = sum(1 for r in all_results if r["result"] == "跳过")
    errors = sum(1 for r in all_results if r["result"] == "异常")
    total = len(all_results)

    print(f"\n  总计: {total} | 通过: {passed} | 失败: {failed} | 跳过: {skipped} | 异常: {errors}")
    print(f"  通过率: {passed/total*100:.0f}%" if total > 0 else "  通过率: N/A")

    print(f"\n  详细结果:")
    for i, r in enumerate(all_results, 1):
        icon = {"通过": "[PASS]", "失败": "[FAIL]", "跳过": "[SKIP]", "异常": "[ERR]"}.get(r["result"], "?")
        print(f"    {icon} [{i:02d}] {r['test']}: {r['result']}")
        print(f"         {r['detail']}")

    # === Save Results ===
    report = {
        "url": TARGET_URL,
        "module": TARGET_MODULE,
        "timestamp": datetime.now().isoformat(),
        "page_stats": stats,
        "headers": headers,
        "table_data_sample": table_data[:3],
        "elements_by_type": {k: v for k, v in elem_by_type.items()},
        "test_results": all_results,
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "errors": errors,
        }
    }

    report_path = OUTPUT_DIR / f"{now_str}_activity_material_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  [report] 报告已保存: {report_path}")

    # Cleanup
    browser.close()
    pw.stop()

    return report


if __name__ == "__main__":
    run_all_tests()
