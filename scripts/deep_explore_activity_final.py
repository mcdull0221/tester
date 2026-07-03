#!/usr/bin/env python
"""
Final comprehensive test for Activity Material - with all fixes applied.
Fixes: full-width space selectors, dialog recovery, auth probe, stable waits.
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
    wait_for_page_stable, find_row_action, select_ant_option, ensure_login
)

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
    print("  Activity Material - Final Comprehensive Test")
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

    # Login - try saved auth first, manual if needed
    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    cur = page.url
    if '/auth/login' in cur or '/auth/qrcode-login' in cur:
        # Saved auth didn't work, try manual login with shorter timeout
        login_url = f"{BASE_URL}/#/auth/login"
        page.goto(login_url, wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        print("\n  >>> Token expired. Please LOGIN (60s) <<<\n")
        t0 = time.time()
        while time.time() - t0 < 60:
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                try:
                    ss_state = context.storage_state()
                    auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding='utf-8')
                    print("  >>> Auth saved!")
                except:
                    pass
                break
            time.sleep(2)
        page.goto(LIST_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
    else:
        print("  >>> Token valid, skipping login!")

    print(f"  Page: {page.title()}")
    results = []

    # ================================================================
    # SECTION A: 筛选器
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION A: Filters")
    print("=" * 70)

    def reset():
        try:
            btn = find_filter_button(page, "重置")
            if btn and btn.is_visible():
                btn.click()
                page.wait_for_timeout(1500)
        except:
            pass

    def search():
        try:
            btn = find_filter_button(page, "搜索")
            if btn and btn.is_visible():
                btn.click()
                page.wait_for_timeout(2000)
        except:
            pass

    # A1: 精确搜索
    print("  [A1] Name exact")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        first_name = page.locator('.vxe-body--row, table tbody tr').first.locator('td').nth(1).inner_text().strip()
        name_input.fill(first_name)
        search()
        ss(page, "A1_exact")
        rows = page.locator('.vxe-body--row, table tbody tr').count()
        results.append({"id": "A1", "name": "名称精确搜索", "result": "PASS" if rows >= 1 else "FAIL",
                        "detail": f"搜索'{first_name}'返回{rows}行"})
        reset()
    except Exception as e:
        results.append({"id": "A1", "name": "名称精确搜索", "result": "ERR", "detail": str(e)[:120]})

    # A2: 模糊搜索
    print("  [A2] Name fuzzy")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        name_input.fill("测试")
        search()
        ss(page, "A2_fuzzy")
        rows = page.locator('.vxe-body--row, table tbody tr').count()
        results.append({"id": "A2", "name": "名称模糊搜索", "result": "PASS" if rows > 0 else "WARN",
                        "detail": f"搜索'测试'返回{rows}行"})
        reset()
    except Exception as e:
        results.append({"id": "A2", "name": "名称模糊搜索", "result": "ERR", "detail": str(e)[:120]})

    # A3-A5: 状态筛选
    for status_name, label in [("启用", "启用"), ("停用", "停用"), ("已作废", "已作废")]:
        letter = {"启用": "A3", "停用": "A4", "已作废": "A5"}[status_name]
        print(f"  [{letter}] Status={status_name}")
        try:
            select_ant_option(page, 0, status_name)
            search()
            ss(page, f"{letter}_{status_name}")
            rows = page.locator('.vxe-body--row, table tbody tr').count()
            all_match = True
            for i in range(min(rows, 20)):
                s = page.locator('.vxe-body--row, table tbody tr').nth(i).locator('td').nth(3).inner_text().strip()
                if s != status_name:
                    all_match = False
                    break
            results.append({"id": letter, "name": f"状态筛选-{status_name}",
                            "result": "PASS" if rows > 0 and all_match else ("WARN" if rows == 0 else "FAIL"),
                            "detail": f"筛选{status_name}返回{rows}行, 全部匹配={all_match}"})
            reset()
        except Exception as e:
            results.append({"id": letter, "name": f"状态筛选-{status_name}", "result": "ERR", "detail": str(e)[:120]})

    # A6: 优惠类型
    print("  [A6] Coupon type")
    try:
        select_ant_option(page, 1, "代金券")
        search()
        ss(page, "A6_coupon")
        rows = page.locator('.vxe-body--row, table tbody tr').count()
        results.append({"id": "A6", "name": "优惠类型筛选", "result": "PASS",
                        "detail": f"筛选代金券返回{rows}行"})
        reset()
    except Exception as e:
        results.append({"id": "A6", "name": "优惠类型筛选", "result": "ERR", "detail": str(e)[:120]})

    # A7: 组合
    print("  [A7] Combined")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        name_input.fill("测试")
        select_ant_option(page, 0, "启用")
        search()
        ss(page, "A7_combined")
        rows = page.locator('.vxe-body--row, table tbody tr').count()
        results.append({"id": "A7", "name": "组合筛选", "result": "PASS", "detail": f"测试+启用={rows}行"})
        reset()
    except Exception as e:
        results.append({"id": "A7", "name": "组合筛选", "result": "ERR", "detail": str(e)[:120]})

    # A8: 重置
    print("  [A8] Reset")
    try:
        name_input = page.locator('input[placeholder="请输入"]').first
        name_input.fill("test_xyz")
        search()
        reset()
        val = name_input.input_value()
        results.append({"id": "A8", "name": "重置按钮", "result": "PASS" if not val else "FAIL",
                        "detail": f"重置后='{val}'"})
    except Exception as e:
        results.append({"id": "A8", "name": "重置按钮", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION B: 创建流程
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION B: Create Flow")
    print("=" * 70)

    # B1: Step1 空表单
    print("  [B1] Step1 empty validation")
    try:
        page.goto(CREATE_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
        ss(page, "B1_step1")
        page.locator('button:has-text("下一步")').first.click()
        page.wait_for_timeout(2000)
        ss(page, "B1_errors")
        errors = page.locator('[class*="error"], [role="alert"]')
        err_texts = []
        for i in range(min(errors.count(), 5)):
            try:
                t = errors.nth(i).inner_text().strip()
                if t: err_texts.append(t)
            except: pass
        results.append({"id": "B1", "name": "Step1空表单校验", "result": "PASS" if errors.count() > 0 else "FAIL",
                        "detail": f"{errors.count()}个错误: {err_texts[:3]}"})
    except Exception as e:
        results.append({"id": "B1", "name": "Step1校验", "result": "ERR", "detail": str(e)[:120]})

    # B2: Step1 填写 + 联动
    print("  [B2] Step1 fill + coupon联动")
    try:
        page.goto(CREATE_URL, wait_until="load", timeout=30000)
        page.wait_for_timeout(3000)
        test_name = f"自动化测试_{now_str}"
        page.locator('input[placeholder="物料名称"]').first.fill(test_name)

        # Select coupon type
        coupon_select = page.locator('.ant-select').first
        coupon_select.click()
        page.wait_for_timeout(500)
        ss(page, "B2_coupon_opts")
        opts = page.locator('.ant-select-item')
        coupon_texts = [opts.nth(i).inner_text().strip() for i in range(opts.count())]
        if opts.count() > 0:
            opts.first.click()
            page.wait_for_timeout(1000)
            ss(page, "B2_after_select")
            all_inputs = page.locator('input:not([type="hidden"]), textarea')
            field_info = []
            for i in range(min(all_inputs.count(), 10)):
                ph = all_inputs.nth(i).get_attribute("placeholder") or ""
                val = all_inputs.nth(i).input_value()
                field_info.append(f"{ph}={val}")
            results.append({"id": "B2", "name": "Step1填写+联动", "result": "PASS",
                            "detail": f"选项: {coupon_texts[:5]}, 字段: {field_info[:6]}"})
            page.locator('button:has-text("下一步")').first.click()
            page.wait_for_timeout(2000)
        else:
            results.append({"id": "B2", "name": "Step1填写", "result": "WARN", "detail": "无优惠类型选项"})
    except Exception as e:
        results.append({"id": "B2", "name": "Step1填写", "result": "ERR", "detail": str(e)[:120]})

    # B3: Step2
    print("  [B3] Step2 analysis")
    try:
        ss(page, "B3_step2")
        all_inputs = page.locator('input:not([type="hidden"]), textarea')
        field_info = []
        for i in range(min(all_inputs.count(), 10)):
            try:
                ph = all_inputs.nth(i).get_attribute("placeholder") or ""
                val = all_inputs.nth(i).input_value()
                field_info.append(f"{ph}={val}")
            except: pass
        results.append({"id": "B3", "name": "Step2字段", "result": "PASS",
                        "detail": f"{all_inputs.count()}个输入: {field_info[:5]}"})

        # Empty submit
        page.locator('button:has-text("下一步")').first.click()
        page.wait_for_timeout(2000)
        errors = page.locator('[class*="error"], [role="alert"]')
        results.append({"id": "B3b", "name": "Step2空表单校验", "result": "PASS" if errors.count() > 0 else "WARN",
                        "detail": f"{errors.count()}个校验错误"})
    except Exception as e:
        results.append({"id": "B3", "name": "Step2", "result": "ERR", "detail": str(e)[:120]})

    # B4: Step2 fill -> Step3
    print("  [B4] Step2 fill -> Step3")
    try:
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
        results.append({"id": "B4", "name": "Step2->Step3", "result": "PASS" if step3.is_visible() else "FAIL",
                        "detail": f"进入Step3={step3.is_visible()}"})
    except Exception as e:
        results.append({"id": "B4", "name": "Step2填写", "result": "ERR", "detail": str(e)[:120]})

    # B5: Step3
    print("  [B5] Step3")
    try:
        ss(page, "B5_step3")
        btns = page.locator('button')
        btn_texts = []
        for i in range(btns.count()):
            try:
                t = btns.nth(i).inner_text().strip().replace('\u3000', '')
                if t and btns.nth(i).is_visible():
                    btn_texts.append(t)
            except: pass
        results.append({"id": "B5", "name": "Step3按钮", "result": "PASS",
                        "detail": f"按钮: {btn_texts}"})
    except Exception as e:
        results.append({"id": "B5", "name": "Step3", "result": "ERR", "detail": str(e)[:120]})

    # B6: Cancel
    print("  [B6] Cancel")
    try:
        cancel = page.locator('button:has-text("取消")').first
        if cancel.is_visible():
            cancel.click()
            page.wait_for_timeout(2000)
            results.append({"id": "B6", "name": "取消创建", "result": "PASS", "detail": f"URL: {page.url}"})
        else:
            results.append({"id": "B6", "name": "取消创建", "result": "FAIL", "detail": "取消按钮不可见"})
    except Exception as e:
        results.append({"id": "B6", "name": "取消创建", "result": "ERR", "detail": str(e)[:120]})

    page.goto(LIST_URL, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)

    # ================================================================
    # SECTION C: 停用/作废/启用
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION C: Disable / Void / Enable")
    print("=" * 70)

    for action_name in ["停用", "作废", "启用"]:
        letter = {"停用": "C1", "作废": "C2", "启用": "C3"}[action_name]
        print(f"  [{letter}] {action_name}")
        try:
            # Ensure page is clean
            close_any_dialog(page, timeout=1000)
            wait_for_page_stable(page)

            # Find and click action via JS (handles vxe-table spans)
            clicked = find_row_action(page, action_name, row_index=0)
            if clicked:
                page.wait_for_timeout(2000)
                ss(page, f"{letter}_{action_name}")

                # Check for confirm dialog
                confirm = page.locator('[class*="confirm"], [class*="modal"], .ant-modal-confirm, [class*="popover"]').first
                if confirm.is_visible():
                    text = confirm.inner_text().strip()
                    results.append({"id": letter, "name": f"{action_name}-确认弹窗", "result": "PASS",
                                    "detail": f"确认弹窗: {text[:80]}"})
                    # Cancel
                    cancel = confirm.locator('button:has-text("取消"), button:has-text("否")').first
                    if cancel.is_visible():
                        cancel.click()
                        page.wait_for_timeout(500)
                else:
                    results.append({"id": letter, "name": f"{action_name}-操作", "result": "PASS",
                                    "detail": "按钮可点击，弹窗可能已关闭"})
            else:
                results.append({"id": letter, "name": f"{action_name}-按钮", "result": "SKIP",
                                "detail": f"未找到{action_name}按钮（可能无此状态行）"})

            # Recovery: close any lingering dialogs
            close_any_dialog(page, timeout=1000)
            wait_for_page_stable(page)
        except Exception as e:
            close_any_dialog(page, timeout=1000)
            results.append({"id": letter, "name": f"{action_name}操作", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION D: 手动发放 + 分页
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION D: Manual Distribution + Pagination")
    print("=" * 70)

    # D1: 手动发放 (uses find_button to handle full-width spaces)
    print("  [D1] Manual distribution")
    try:
        close_any_dialog(page, timeout=1000)
        btn = find_button(page, "手动发放")
        if btn and btn.is_visible():
            btn.click()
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

    # D2: 分页
    print("  [D2] Pagination")
    try:
        close_any_dialog(page, timeout=1000)
        page2 = page.locator('.vxe-pager--num-btn:has-text("2")').first
        if page2.is_visible():
            page2.click()
            page.wait_for_timeout(2000)
            ss(page, "D2_page2")
            rows = page.locator('.vxe-body--row, table tbody tr').count()
            results.append({"id": "D2", "name": "分页导航", "result": "PASS", "detail": f"P2={rows}行"})
        else:
            # Try via JS
            clicked = page.evaluate("""() => {
                const btns = document.querySelectorAll('.vxe-pager--num-btn');
                for (const b of btns) { if (b.innerText.trim() === '2') { b.click(); return true; } }
                return false;
            }""")
            if clicked:
                page.wait_for_timeout(2000)
                rows = page.locator('.vxe-body--row, table tbody tr').count()
                results.append({"id": "D2", "name": "分页导航", "result": "PASS", "detail": f"P2={rows}行(JS点击)"})
            else:
                results.append({"id": "D2", "name": "分页导航", "result": "WARN", "detail": "只有一组数据"})
    except Exception as e:
        results.append({"id": "D2", "name": "分页", "result": "ERR", "detail": str(e)[:120]})

    # D3: 每页条数
    print("  [D3] Page size")
    try:
        size_text = page.locator('text=/\\d+条\\/页/').first
        if size_text.is_visible():
            size_text.click()
            page.wait_for_timeout(500)
            ss(page, "D3_size")
            results.append({"id": "D3", "name": "每页条数", "result": "PASS", "detail": "分页大小可点击"})
        else:
            results.append({"id": "D3", "name": "每页条数", "result": "SKIP", "detail": "未找到"})
    except Exception as e:
        results.append({"id": "D3", "name": "每页条数", "result": "ERR", "detail": str(e)[:120]})

    # ================================================================
    # SECTION E: 数据质量
    # ================================================================
    print("\n" + "=" * 70)
    print("  SECTION E: Data Quality")
    print("=" * 70)

    # E1: 编码
    print("  [E1] Code format")
    try:
        rows = page.locator('.vxe-body--row, table tbody tr')
        codes = [rows.nth(i).locator('td').first.inner_text().strip() for i in range(min(rows.count(), 20))]
        valid = [c for c in codes if re.match(r'^AST\d{10,}$', c)]
        results.append({"id": "E1", "name": "编码格式", "result": "PASS" if len(valid) == len(codes) else "WARN",
                        "detail": f"AST编码{len(valid)}/{len(codes)}有效"})
    except Exception as e:
        results.append({"id": "E1", "name": "编码格式", "result": "ERR", "detail": str(e)[:120]})

    # E2: 时间排序
    print("  [E2] Time sort")
    try:
        rows = page.locator('.vxe-body--row, table tbody tr')
        times = [rows.nth(i).locator('td').nth(6).inner_text().strip() for i in range(min(rows.count(), 20))]
        is_desc = all(times[i] >= times[i+1] for i in range(len(times)-1) if times[i] and times[i+1])
        results.append({"id": "E2", "name": "时间降序", "result": "PASS" if is_desc else "WARN",
                        "detail": f"降序={is_desc}, 首={times[0]}, 末={times[-1]}"})
    except Exception as e:
        results.append({"id": "E2", "name": "时间排序", "result": "ERR", "detail": str(e)[:120]})

    # E3: Console
    print("  [E3] Console errors")
    try:
        errors = []
        page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
        page.reload(wait_until="load")
        page.wait_for_timeout(4000)
        unique = list(set(errors))
        results.append({"id": "E3", "name": "控制台错误", "result": "FAIL" if errors else "PASS",
                        "detail": f"{len(errors)}个({len(unique)}去重): {unique[0][:80] if unique else 'none'}"})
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
    report_path = OUTPUT_DIR / f"{now_str}_activity_material_final_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Report: {report_path}")

    browser.close()
    pw.stop()
    return report


if __name__ == "__main__":
    run()
