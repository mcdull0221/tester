#!/usr/bin/env python
"""Auto-login to TianXuan SPA with slider captcha automation."""
import os, sys, json, time
if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
from playwright.sync_api import sync_playwright
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from dotenv import load_dotenv
load_dotenv(override=True)


def run():
    print("Auto-login to TianXuan SPA...")
    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False, slow_mo=50)
    context = browser.new_context(viewport={"width": 1920, "height": 1080})
    page = context.new_page()

    # Navigate to login
    page.goto("https://app.example.com/#/auth/login", wait_until="load", timeout=15000)
    page.wait_for_timeout(3000)
    print(f"URL: {page.url}")

    # Step 1: Drag slider captcha
    print("Step 1: Dragging slider...")
    try:
        handle = page.locator('[name="captcha-action"]')
        slider = page.locator('#v-5-form-item')

        if handle.is_visible() and slider.is_visible():
            hb = handle.bounding_box()
            sb = slider.bounding_box()

            page.mouse.move(hb['x'] + hb['width']/2, hb['y'] + hb['height']/2)
            page.wait_for_timeout(300)
            page.mouse.down()
            page.wait_for_timeout(200)

            start_x = hb['x'] + hb['width'] / 2
            start_y = hb['y'] + hb['height'] / 2
            end_x = sb['x'] + sb['width'] - hb['width'] / 2 - 4

            for i in range(1, 31):
                progress = i / 30
                eased = 1 - (1 - progress) ** 2
                page.mouse.move(start_x + (end_x - start_x) * eased, start_y + (i % 5 - 2) * 0.5)
                page.wait_for_timeout(25)

            page.mouse.up()
            page.wait_for_timeout(2000)
            print("  Slider dragged")
        else:
            print("  Slider not found, skipping")
    except Exception as e:
        print(f"  Slider error: {e}")

    # Step 2: Select tenant
    print("Step 2: Selecting tenant...")
    try:
        tenant_btn = page.locator('button:has-text("Super"), [class*="tenant"]').first
        if tenant_btn.is_visible():
            tenant_btn.click()
            page.wait_for_timeout(1000)
            opts = page.locator('[role="option"]')
            if opts.count() > 0:
                opts.first.click()
                page.wait_for_timeout(500)
                print("  Tenant selected")
    except Exception as e:
        print(f"  Tenant error: {e}")

    # Step 3: Fill credentials
    print("Step 3: Filling credentials...")
    try:
        page.locator('input[placeholder*="用户名"]').fill(os.getenv('TEST_USERNAME', ''))
        page.wait_for_timeout(300)
        page.locator('input[placeholder*="密码"]').fill(os.getenv('TEST_PASSWORD', ''))
        page.wait_for_timeout(300)
        print("  Credentials filled")
    except Exception as e:
        print(f"  Fill error: {e}")

    # Step 4: Click login
    print("Step 4: Clicking login...")
    try:
        page.locator('button:has-text("登录")').click()
        page.wait_for_timeout(5000)
        print(f"  URL after login: {page.url}")
    except Exception as e:
        print(f"  Login click error: {e}")

    # Check result
    if '/auth/login' not in page.url and '/auth/qrcode-login' not in page.url:
        print("\nLOGIN SUCCESS!")
        # Save auth state
        auth_path = PROJECT_ROOT / "data" / "auth_state.json"
        ss_state = context.storage_state()
        auth_path.write_text(json.dumps(ss_state, ensure_ascii=False, indent=2), encoding="utf-8")
        cookies = len(ss_state.get('cookies', []))
        print(f"Auth saved! Cookies: {cookies}")

        # Navigate to a page to confirm
        page.goto("https://app.example.com/#/device/list/iot", wait_until="load", timeout=15000)
        page.wait_for_timeout(3000)
        print(f"Confirmed: {page.title()}")
    else:
        print("\nLOGIN FAILED!")
        page.screenshot(path=str(OUTPUT_DIR / "login_failed.png"))

    browser.close()
    pw.stop()


OUTPUT_DIR = PROJECT_ROOT / "data" / "exploration_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    run()
