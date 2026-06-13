#!/usr/bin/env python
"""Explore real order center page and execute cases."""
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


def main():
    print("=" * 60)
    print("Explore Real Order Page + Execute")
    print("=" * 60)

    pw = sync_playwright().start()
    browser = pw.chromium.launch(headless=False)

    auth_path = PROJECT_ROOT / "data" / "auth_state.json"
    ctx_kwargs = {"viewport": {"width": 1920, "height": 1080}}
    if auth_path.exists():
        try:
            ctx_kwargs["storage_state"] = json.loads(auth_path.read_text("utf-8"))
        except:
            pass

    context = browser.new_context(**ctx_kwargs)
    page = context.new_page()

    # Try multiple order URLs
    urls_to_try = [
        "https://app.example.com/#/trade/order/list",
        "https://app.example.com/#/trade/order",
        "https://app.example.com/#/trade",
        "https://app.example.com/#/",
    ]

    print("\nSearching for working order page...")
    for url in urls_to_try:
        page.goto(url, wait_until="load", timeout=15000)
        page.wait_for_timeout(2000)
        title = page.title()
        print(f"  {url[-30:]} -> {title}")

        if '/auth/login' in page.url:
            print("\n>>> Please login <<<")
            time.sleep(30)
            page.goto(url, wait_until="load", timeout=15000)
            page.wait_for_timeout(2000)
            title = page.title()
            print(f"  After login: {title}")

        if '404' not in title:
            print(f"\n  Found working page: {page.url}")
            break

    # Extract elements from current page
    print("\nExtracting page elements...")
    js = """() => {
        const els = [];
        const seen = new Set();
        const sels = ['button','a[href]','input','select','.ant-btn','.ant-menu-item','.ant-tabs-tab'];
        for (const s of sels) {
            try {
                document.querySelectorAll(s).forEach(e => {
                    if (e.offsetParent === null) return;
                    let name = e.getAttribute('aria-label') || e.placeholder || (e.innerText && e.innerText.trim().length < 40 ? e.innerText.trim() : '') || e.id || '';
                    if (name && !seen.has(name) && name.length > 0) { seen.add(name); els.push(name); }
                });
            } catch(ex) {}
        }
        return els.slice(0, 30);
    }"""
    try:
        elements = page.evaluate(js)
        print(f"  Found {len(elements)} elements:")
        for e in elements:
            print(f"    - {e}")
    except:
        elements = []
        print("  Failed to extract elements")

    # Take screenshot
    os.makedirs("data/test_screenshots", exist_ok=True)
    page.screenshot(path="data/test_screenshots/order_page.png")
    print("\nScreenshot saved: data/test_screenshots/order_page.png")

    browser.close()
    pw.stop()


if __name__ == "__main__":
    main()
