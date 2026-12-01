#!/usr/bin/env python
"""Inspect TianXuan sidebar DOM structure."""
import os, sys, json, time
if sys.platform == 'win32':
    import asyncio
    if 'Proactor' not in type(asyncio.get_event_loop_policy()).__name__:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
from playwright.sync_api import sync_playwright
from pathlib import Path

PROJECT_ROOT = Path(r'E:\vibe coding\智能体自动化测试平台')
sys.path.insert(0, str(PROJECT_ROOT))
from dotenv import load_dotenv
load_dotenv(override=True)

pw = sync_playwright().start()
browser = pw.chromium.launch(headless=False)
auth_path = PROJECT_ROOT / 'data' / 'auth_state.json'
ctx_kw = {'viewport': {'width': 1920, 'height': 1080}}
if auth_path.exists():
    try: ctx_kw['storage_state'] = json.loads(auth_path.read_text('utf-8'))
    except: pass
context = browser.new_context(**ctx_kw)
page = context.new_page()

page.goto('https://app.example.com/#/operation/activityMaterial/list', wait_until='load', timeout=30000)
page.wait_for_timeout(3000)

cur = page.url
if '/auth/login' in cur or '/auth/qrcode-login' in cur:
    page.goto('https://app.example.com/#/auth/login', wait_until='load', timeout=15000)
    page.wait_for_timeout(2000)
    print("LOGIN NEEDED - waiting 90s")
    time.sleep(90)
    page.goto('https://app.example.com/#/operation/activityMaterial/list', wait_until='load', timeout=30000)
    page.wait_for_timeout(3000)

print(f"Page: {page.title()}")

# Inspect sidebar structure
js = """() => {
    const result = {};

    // Check various sidebar selectors
    const selectors = [
        '.ant-menu-item',
        '.ant-menu-submenu-title',
        '.ant-menu-submenu',
        '.ant-menu',
        '[class*="sidebar"] [class*="menu"]',
        '[class*="side"] a',
        '[class*="side"] span',
        'nav a',
        'nav span',
        '[class*="menu"] [class*="item"]',
        '[class*="vben"] [class*="menu"]',
    ];

    result.selector_counts = {};
    for (const sel of selectors) {
        try {
            const els = document.querySelectorAll(sel);
            result.selector_counts[sel] = els.length;
        } catch(e) {
            result.selector_counts[sel] = 'error: ' + e.message;
        }
    }

    // Get left sidebar HTML structure
    const sidebar = document.querySelector('[class*="sidebar"], [class*="side-menu"], [class*="layout-side"]');
    if (sidebar) {
        result.sidebar_classes = sidebar.className.substring(0, 200);
        result.sidebar_children = [];
        for (let i = 0; i < Math.min(sidebar.children.length, 5); i++) {
            result.sidebar_children.push({
                tag: sidebar.children[i].tagName,
                classes: sidebar.children[i].className.substring(0, 100),
                childCount: sidebar.children[i].children.length,
            });
        }
    }

    // Get all menu-like elements with text
    const allEls = document.querySelectorAll('*');
    result.menu_texts = [];
    const seen = new Set();
    for (const el of allEls) {
        if (el.children.length > 2) continue; // skip containers
        const text = el.innerText ? el.innerText.trim() : '';
        if (text && text.length > 1 && text.length < 20 && !seen.has(text)) {
            const classes = el.className || '';
            if (classes.includes('menu') || classes.includes('side') || classes.includes('nav') ||
                classes.includes('item') || classes.includes('sub')) {
                seen.add(text);
                result.menu_texts.push({text, tag: el.tagName, classes: classes.substring(0, 80)});
            }
        }
    }

    return result;
}"""

data = page.evaluate(js)
print(json.dumps(data, ensure_ascii=False, indent=2))

browser.close()
pw.stop()
