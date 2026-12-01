#!/usr/bin/env python
"""
Shared utilities for TianXuan SPA exploration tests.
Fixes: encoding selectors, dialog recovery, auth probe, stable waits.
"""
import os, sys, json, time, re
from pathlib import Path
from urllib import request as url_request
from loguru import logger

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


# ============================================================
# Fix 1: Button text with full-width spaces
# ============================================================

def find_button(page, text, timeout=5000):
    """Find a button ignoring full-width spaces (U+3000) in text.
    
    TianXuan SPA buttons like "手 动 发 放" have full-width spaces
    between characters. Playwright :has-text() can't match them.
    Strategy: normalize text, then use getByText with regex.
    """
    # Normalize: remove all spaces (full-width and half-width)
    normalized = text.replace('\u3000', '').replace(' ', '')
    
    # Strategy 1: getByText with exact=false (handles whitespace)
    try:
        btn = page.get_by_text(normalized, exact=False)
        if btn.count() > 0:
            return btn.first
    except:
        pass
    
    # Strategy 2: XPath with normalize-space
    try:
        btn = page.locator(f'xpath=//button[normalize-space(translate(text(),"\\u3000"," "))="{text}" or normalize-space(translate(text(),"\\u3000"," "))="{normalized}"]')
        if btn.count() > 0:
            return btn.first
    except:
        pass
    
    # Strategy 3: CSS + JS evaluate
    try:
        btn = page.locator(f'button:has-text("{normalized}")')
        if btn.count() > 0:
            return btn.first
    except:
        pass
    
    # Strategy 4: Find by class (ant-btn) + partial text match via JS
    try:
        result = page.evaluate(f"""() => {{
            const btns = document.querySelectorAll('button');
            const target = '{normalized}';
            for (const b of btns) {{
                const t = b.innerText.replace(/\\s+/g, '');
                if (t.includes(target)) return true;
            }}
            return false;
        }}""")
        if result:
            return _JsButtonLocator(page, normalized)
    except:
        pass
    
    return None


def find_filter_button(page, text):
    """Find a button specifically in the filter/search area (not top nav bar).
    
    TianXuan SPA has TWO search buttons:
    1. Top nav bar: global search with Ctrl+K shortcut
    2. Filter area: page-specific search/reset buttons
    
    This function targets #2 by scoping to the filter container.
    """
    normalized = text.replace('\u3000', '').replace(' ', '')
    
    # Strategy 1: Find button inside the filter area (right-aligned button group)
    # The filter buttons are in a div with class containing "text-right" and "pb-2"
    # and are ant-btn-primary (搜索 blue) or ant-btn-default (重置 white)
    try:
        btn = page.locator(
            f'div.text-right button.ant-btn:has-text("{normalized}"), '
            f'div[class*="text-right"] button.ant-btn:has-text("{normalized}")'
        ).first
        if btn.is_visible():
            return btn
    except:
        pass
    
    # Strategy 2: JS - find the ant-btn in the filter area, skip header/nav
    try:
        result = page.evaluate(f"""() => {{
            // Find all buttons with matching text
            const btns = document.querySelectorAll('button.ant-btn');
            const target = '{normalized}';
            for (const b of btns) {{
                const t = b.innerText.replace(/\\u3000/g, '').replace(/\\s+/g, '');
                if (!t.includes(target)) continue;
                // Skip if inside header/nav/top bar
                const parent = b.closest('header, nav, [class*="header"], [class*="nav"], [class*="layout-header"]');
                if (parent) continue;
                // Must be visible
                if (b.offsetParent === null) continue;
                return true;
            }}
            return false;
        }}""")
        if result:
            return _JsFilterButtonLocator(page, normalized)
    except:
        pass
    
    # Strategy 3: Fallback to find_button (may match wrong one)
    return find_button(page, text)


class _JsButtonLocator:
    """Fake locator that clicks via JS when Playwright selectors fail."""
    def __init__(self, page, text):
        self._page = page
        self._text = text
    
    def click(self, **kwargs):
        js = (
            "() => {"
            "  const btns = document.querySelectorAll('button');"
            "  const target = '" + self._text + "';"
            "  for (const b of btns) {"
            "    const t = b.innerText.replace(/\\s+/g, '');"
            "    if (t.includes(target)) { b.click(); return; }"
            "  }"
            "}"
        )
        self._page.evaluate(js)
    
    def is_visible(self):
        js = (
            "() => {"
            "  const btns = document.querySelectorAll('button');"
            "  const target = '" + self._text + "';"
            "  for (const b of btns) {"
            "    const t = b.innerText.replace(/\\s+/g, '');"
            "    if (t.includes(target) && b.offsetParent !== null) return true;"
            "  }"
            "  return false;"
            "}"
        )
        return self._page.evaluate(js)
    
    def inner_text(self):
        js = (
            "() => {"
            "  const btns = document.querySelectorAll('button');"
            "  const target = '" + self._text + "';"
            "  for (const b of btns) {"
            "    const t = b.innerText.replace(/\\s+/g, '');"
            "    if (t.includes(target)) return b.innerText.trim();"
            "  }"
            "  return '';"
            "}"
        )
        return self._page.evaluate(js)


class _JsFilterButtonLocator:
    """Fake locator that clicks the FILTER AREA button (not top nav) via JS."""
    def __init__(self, page, text):
        self._page = page
        self._text = text
    
    def click(self, **kwargs):
        js = (
            "() => {"
            "  const btns = document.querySelectorAll('button.ant-btn');"
            "  const target = '" + self._text + "';"
            "  for (const b of btns) {"
            "    const t = b.innerText.replace(/\\u3000/g, '').replace(/\\s+/g, '');"
            "    if (!t.includes(target)) continue;"
            "    const parent = b.closest('header, nav, [class*=\"header\"], [class*=\"nav\"], [class*=\"layout-header\"]');"
            "    if (parent) continue;"
            "    if (b.offsetParent === null) continue;"
            "    b.click();"
            "    return;"
            "  }"
            "}"
        )
        self._page.evaluate(js)
    
    def is_visible(self):
        js = (
            "() => {"
            "  const btns = document.querySelectorAll('button.ant-btn');"
            "  const target = '" + self._text + "';"
            "  for (const b of btns) {"
            "    const t = b.innerText.replace(/\\u3000/g, '').replace(/\\s+/g, '');"
            "    if (!t.includes(target)) continue;"
            "    const parent = b.closest('header, nav, [class*=\"header\"], [class*=\"nav\"], [class*=\"layout-header\"]');"
            "    if (parent) continue;"
            "    if (b.offsetParent !== null) return true;"
            "  }"
            "  return false;"
            "}"
        )
        return self._page.evaluate(js)
    
    def inner_text(self):
        js = (
            "() => {"
            "  const btns = document.querySelectorAll('button.ant-btn');"
            "  const target = '" + self._text + "';"
            "  for (const b of btns) {"
            "    const t = b.innerText.replace(/\\u3000/g, '').replace(/\\s+/g, '');"
            "    if (!t.includes(target)) continue;"
            "    const parent = b.closest('header, nav, [class*=\"header\"], [class*=\"nav\"], [class*=\"layout-header\"]');"
            "    if (parent) continue;"
            "    return b.innerText.trim();"
            "  }"
            "  return '';"
            "}"
        )
        return self._page.evaluate(js)


# ============================================================
# Fix 2: Dialog/modal recovery
# ============================================================
# Fix 2: Dialog/modal recovery
# ============================================================

def close_any_dialog(page, timeout=2000):
    """Close any open modal/dialog/popover before continuing.
    
    After operations like disable/void, a confirmation dialog may be
    open and block subsequent element interactions.
    """
    try:
        # Try modal close button
        close_btn = page.locator('[class*="modal"] [aria-label="Close"], [class*="modal"] .ant-modal-close, [class*="confirm"] button:has-text("取消")').first
        if close_btn.is_visible(timeout=timeout):
            close_btn.click()
            page.wait_for_timeout(500)
            return True
    except:
        pass
    
    try:
        # Try popover cancel
        cancel = page.locator('[class*="popover"] button:has-text("取消"), [class*="popconfirm"] button:has-text("取消")').first
        if cancel.is_visible(timeout=timeout):
            cancel.click()
            page.wait_for_timeout(500)
            return True
    except:
        pass
    
    try:
        # Press Escape as fallback
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)
    except:
        pass
    
    return False


def wait_for_page_stable(page, timeout=3000):
    """Wait for page to stabilize after operations (no pending requests)."""
    try:
        page.wait_for_load_state("networkidle", timeout=timeout)
    except:
        pass
    page.wait_for_timeout(500)


def safe_operation(func, page, *args, **kwargs):
    """Wrap an operation with dialog recovery and page stability checks."""
    try:
        result = func(page, *args, **kwargs)
        wait_for_page_stable(page)
        return result
    except Exception as e:
        # Try to recover by closing dialogs
        close_any_dialog(page, timeout=1000)
        wait_for_page_stable(page)
        raise e


# ============================================================
# Fix 3: Auth probe - check if token is valid before manual login
# ============================================================

def is_auth_valid(base_url="https://app.example.com"):
    """Check if saved auth token is still valid via API probe.
    
    TianXuan returns HTTP 200 even for expired tokens,
    so we must check the JSON body for ok=0 code=401.
    """
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    if not auth_path.exists():
        return False
    
    try:
        auth_data = json.loads(auth_path.read_text("utf-8"))
        # Extract cookies
        cookies = auth_data.get("cookies", [])
        cookie_str = "; ".join(f"{c['name']}={c['value']}" for c in cookies if "tianxuan" in c.get("domain", "") or "yonwan" in c.get("domain", ""))
        
        if not cookie_str:
            return False
        
        # Probe API
        req = url_request.Request(
            f"{base_url}/api/user/info",
            headers={"Cookie": cookie_str, "Content-Type": "application/json"},
            method="GET"
        )
        with url_request.urlopen(req, timeout=10) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            # Check for auth failure in response body
            if body.get("ok") == 0 or str(body.get("code")) == "401":
                return False
            return True
    except Exception as e:
        logger.debug(f"Auth probe failed: {e}")
        return False


# ============================================================
# Fix 4: Stable login flow
# ============================================================

def ensure_login(page, context, base_url, login_timeout=60):
    """Ensure user is logged in. Returns True if login succeeded.
    
    Flow:
    1. Navigate to target page
    2. If redirected to login, try saved auth first
    3. If auth expired, open manual login with shorter timeout
    4. Save auth state on success
    """
    target_url = f"{base_url}/#/operation/activityMaterial/list"
    page.goto(target_url, wait_until="load", timeout=30000)
    page.wait_for_timeout(3000)
    
    cur = page.url
    if '/auth/login' not in cur and '/auth/qrcode-login' not in cur:
        # Already logged in
        return True
    
    # Try saved auth first
    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    if auth_path.exists():
        try:
            auth_data = json.loads(auth_path.read_text("utf-8"))
            # Re-create context with auth state
            page.goto(target_url, wait_until="load", timeout=30000)
            page.wait_for_timeout(3000)
            if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
                return True
        except:
            pass
    
    # Manual login needed
    login_url = f"{base_url}/#/auth/login"
    page.goto(login_url, wait_until="load", timeout=15000)
    page.wait_for_timeout(2000)
    
    print(f"\n  >>> Please LOGIN in browser ({login_timeout}s) <<<")
    print(f"  >>> URL: {login_url} <<<\n")
    
    t0 = time.time()
    while time.time() - t0 < login_timeout:
        if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
            # Save auth state
            try:
                ss_state = context.storage_state()
                auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding='utf-8')
                print("  >>> Auth state saved!")
            except:
                pass
            return True
        time.sleep(2)
    
    print("  >>> Login timeout!")
    return False


# ============================================================
# Fix 5: vxe-table row action finder
# ============================================================

def find_row_action(page, action_text, row_index=0):
    """Find action element in vxe-table row.
    
    vxe-table renders actions as <span> inside .vxe-cell,
    not as <a> or <button>. Use JS evaluation for reliable matching.
    """
    result = page.evaluate(f"""() => {{
        const rows = document.querySelectorAll('.vxe-body--row, table tbody tr');
        if (rows.length <= {row_index}) return null;
        const row = rows[{row_index}];
        const spans = row.querySelectorAll('span');
        for (const s of spans) {{
            if (s.innerText.trim() === '{action_text}' && s.offsetParent !== null) {{
                // Click via dispatching event
                s.click();
                return true;
            }}
        }}
        // Also try buttons
        const btns = row.querySelectorAll('button');
        for (const b of btns) {{
            if (b.innerText.trim() === '{action_text}' && b.offsetParent !== null) {{
                b.click();
                return true;
            }}
        }}
        return false;
    }}""")
    return result


def find_row_action_locator(page, action_text, row_index=0):
    """Return a Playwright locator for action in vxe-table row."""
    # Use getByText which handles whitespace better
    loc = page.locator(f'.vxe-body--row, table tbody tr').nth(row_index).get_by_text(action_text, exact=True)
    if loc.count() > 0:
        return loc.first
    # Fallback: find by normalized text
    loc = page.locator(f'.vxe-body--row, table tbody tr').nth(row_index).locator(f'span:text-is("{action_text}")')
    if loc.count() > 0:
        return loc.first
    return None


# ============================================================
# Fix 6: Ant Design Select interaction
# ============================================================

def select_ant_option(page, select_index, option_text):
    """Select an option from Ant Design Select dropdown.
    
    Ant Design Select uses a hidden <select> + custom dropdown.
    Must click the trigger, wait for dropdown, then click option.
    """
    selects = page.locator('.ant-select')
    if selects.count() <= select_index:
        return False
    
    selects.nth(select_index).click()
    page.wait_for_timeout(500)
    
    # Find option in dropdown
    option = page.locator(f'.ant-select-item:has-text("{option_text}")').first
    if option.is_visible():
        option.click()
        page.wait_for_timeout(300)
        return True
    
    # Fallback: try role=option
    option = page.locator(f'[role="option"]:has-text("{option_text}")').first
    if option.is_visible():
        option.click()
        page.wait_for_timeout(300)
        return True
    
    # Close dropdown
    page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    return False


# ============================================================
# Export all
# ============================================================

if __name__ == "__main__":
    print("Testing utility functions...")
    
    # Test auth probe
    valid = is_auth_valid()
    print(f"  Auth valid: {valid}")
    
    # Test button normalization
    test_cases = [
        ("搜 索", "搜索"),
        ("重 置", "重置"),
        ("手 动 发 放", "手动发放"),
        ("创 建 活 动 物 料", "创建活动物料"),
    ]
    for original, normalized in test_cases:
        norm = original.replace('\u3000', '').replace(' ', '')
        print(f"  '{original}' -> '{norm}' (expected '{normalized}'): {'OK' if norm == normalized else 'MISMATCH'}")
    
    print("Done!")


# ============================================================
# Auto-login with CDP slider captcha
# ============================================================

def do_login(page, context):
    """Auto-login to TianXuan SPA using CDP slider captcha automation.

    Flow: 示例租户 -> 环境变量中的测试账号 -> 拖拽滑块 to right end -> login
    Returns: True if login succeeded, False otherwise.
    """
    import math

    page.goto("https://app.example.com/#/auth/login", wait_until="load", timeout=15000)
    page.wait_for_timeout(3000)
    if '/auth/login' not in page.url:
        return True  # Already logged in

    logger.info("[do_login] Starting auto-login...")

    # Step 1: Select tenant
    try:
        page.locator('button:has-text("Super")').click()
        page.wait_for_timeout(1000)
        opts = page.locator('[role="option"]')
        if opts.count() > 0:
            opts.first.click()
            page.wait_for_timeout(500)
    except:
        pass

    # Step 2: Fill credentials
    page.locator('input[placeholder*="用户"]').first.fill(os.getenv('TEST_USERNAME', ''))
    page.wait_for_timeout(200)
    page.locator('input[placeholder*="密码"]').fill(os.getenv('TEST_PASSWORD', ''))
    page.wait_for_timeout(200)

    # Step 3: Drag slider to right end via CDP
    try:
        cdp = context.new_cdp_session(page)
        handle = page.locator('[name="captcha-action"]')
        track = page.locator('#v-5-form-item')
        hb = handle.bounding_box()
        tb = track.bounding_box()

        cx = hb['x'] + hb['width'] / 2
        cy = hb['y'] + hb['height'] / 2
        end_x = tb['x'] + tb['width'] - hb['width'] / 2 - 2
        dist = end_x - cx

        cdp.send("Input.dispatchMouseEvent", {"type": "mousePressed", "x": cx, "y": cy, "button": "left", "clickCount": 1})
        page.wait_for_timeout(50)

        for i in range(1, 81):
            p = i / 80
            e = (1 - math.cos(p * math.pi)) / 2
            cdp.send("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": cx + dist * e, "y": cy + math.sin(p * math.pi * 6) * 1.5, "button": "left"})
            page.wait_for_timeout(18)

        page.wait_for_timeout(100)
        cdp.send("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": end_x, "y": cy, "button": "left", "clickCount": 1})
        page.wait_for_timeout(2000)
        cdp.detach()
    except Exception as e:
        logger.error(f"[do_login] Slider drag failed: {e}")
        return False

    # Step 4: Click login
    page.locator('button:has-text("登录")').click()
    page.wait_for_timeout(5000)

    if '/auth/login' not in page.url:
        # Save auth state
        try:
            auth_path = PROJECT_ROOT / "data" / "auth_state.json"
            auth_path.write_text(json.dumps(context.storage_state(), ensure_ascii=False, indent=2), encoding="utf-8")
            logger.info("[do_login] Auth state saved")
        except:
            pass
        return True

    return False
