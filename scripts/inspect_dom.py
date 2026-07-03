#!/usr/bin/env python
"""Inspect DOM structure to find correct selectors."""
import sys, json, os, time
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
print(f"URL: {page.url}")

js = """() => {
    const result = {};

    // All buttons
    const btns = document.querySelectorAll('button');
    result.buttons = [];
    btns.forEach(b => {
        const text = b.innerText.trim();
        if (text && text.length < 30 && b.offsetParent !== null) {
            result.buttons.push({
                text: text,
                tag: b.tagName,
                classes: b.className.substring(0, 100),
                parent: b.parentElement ? b.parentElement.tagName + '.' + (b.parentElement.className || '').substring(0, 50) : ''
            });
        }
    });

    // Table action links in first row
    const rows = document.querySelectorAll('table tbody tr');
    if (rows.length > 0) {
        const lastCell = rows[0].querySelector('td:last-child');
        if (lastCell) {
            result.firstRowActions = [];
            const children = lastCell.querySelectorAll('*');
            children.forEach(c => {
                const text = c.innerText ? c.innerText.trim() : '';
                if (text && text.length < 15 && c.children.length === 0) {
                    result.firstRowActions.push({
                        text: text,
                        tag: c.tagName,
                        classes: (c.className || '').substring(0, 80),
                        href: c.getAttribute('href') || '',
                        cursor: window.getComputedStyle(c).cursor
                    });
                }
            });
        }
    }

    // Comboboxes / Selects
    const combos = document.querySelectorAll('[role="combobox"], [class*="select-trigger"], [class*="SelectTrigger"]');
    result.comboboxes = [];
    combos.forEach(c => {
        result.comboboxes.push({
            text: c.innerText.trim().substring(0, 30),
            tag: c.tagName,
            classes: (c.className || '').substring(0, 100),
            role: c.getAttribute('role')
        });
    });

    // Pagination
    const pag = document.querySelector('[class*="pagination"]');
    result.pagination = pag ? {
        html: pag.outerHTML.substring(0, 800),
        classes: pag.className
    } : null;

    // Search area buttons (搜索, 重置, 收起)
    const searchArea = document.querySelector('[class*="search"], [class*="filter"], [class*="query"]');
    result.searchArea = searchArea ? searchArea.outerHTML.substring(0, 500) : 'not found';

    return result;
}"""

data = page.evaluate(js)
output = json.dumps(data, ensure_ascii=False, indent=2)
out_path = PROJECT_ROOT / 'data' / 'exploration_results' / 'dom_inspect.json'
out_path.write_text(output, encoding='utf-8')
print(output)

browser.close()
pw.stop()
