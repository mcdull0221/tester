"""Phase 0 - Step 1: Explore target page DOM structure
Target: https://app.example.com/#/auth/login
"""
from playwright.sync_api import sync_playwright
import json

TARGET_URL = "https://app.example.com/#/auth/login"
OUTPUT_FILE = "data/page_snapshots/login_page_analysis.json"

with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page(viewport={'width': 1920, 'height': 1080})

    print(f"[1/5] Navigating to {TARGET_URL}...")
    page.goto(TARGET_URL, wait_until='networkidle', timeout=30000)
    page.wait_for_timeout(2000)  # Extra wait for SPA rendering

    print(f"[2/5] Page title: {page.title()}")
    print(f"[3/5] Current URL: {page.url}")

    # Extract all interactive elements with their attributes
    print("[4/5] Extracting interactive elements...")

    elements_data = page.evaluate("""() => {
        const interactiveSelectors = [
            'button', 'input', 'a', 'select', 'textarea', 'form',
            '[role="button"]', '[role="tab"]', '[role="link"]',
            '[onclick]', '[data-*]'
        ];

        const results = [];
        const seen = new Set();

        function extractElement(el) {
            if (!el || !el.tagName) return null;

            const tag = el.tagName.toLowerCase();
            const attrs = {};

            // Collect key attributes
            const keyAttrs = ['id', 'class', 'name', 'type', 'placeholder',
                            'href', 'role', 'aria-label', 'value', 'for',
                            'data-testid', 'data-name', 'data-id', 'data-key',
                            'data-type', 'data-action', 'data-cy'];

            for (const attr of keyAttrs) {
                const val = el.getAttribute(attr);
                if (val) attrs[attr] = val;
            }

            // Collect all data-* attributes
            if (el.dataset) {
                for (const [key, val] of Object.entries(el.dataset)) {
                    attrs[`data-${key}`] = val;
                }
            }

            const text = (el.textContent || '').trim().substring(0, 100);
            const isVisible = !!(el.offsetParent || el.getClientRects().length);

            // Build CSS selector suggestions
            let cssSelector = '';
            if (attrs.id) cssSelector = `#${attrs.id}`;
            else if (attrs['data-testid']) cssSelector = `[data-testid="${attrs['data-testid']}"]`;
            else if (attrs.name) cssSelector = `${tag}[name="${attrs.name}"]`;
            else if (attrs.type) cssSelector = `${tag}[type="${attrs.type}"]`;
            else if (attrs.role) cssSelector = `[role="${attrs.role}"]`;

            const uniqueKey = `${tag}|${cssSelector}|${text}`;
            if (seen.has(uniqueKey)) return null;
            seen.add(uniqueKey);

            return {
                tag,
                text: text.substring(0, 80),
                isVisible,
                attributes: attrs,
                cssSelector,
                boundingBox: el.getBoundingClientRect ? {
                    x: Math.round(el.getBoundingClientRect().x),
                    y: Math.round(el.getBoundingClientRect().y),
                    w: Math.round(el.getBoundingClientRect().width),
                    h: Math.round(el.getBoundingClientRect().height)
                } : null
            };
        }

        // Find all interactive elements
        for (const sel of interactiveSelectors) {
            try {
                const els = document.querySelectorAll(sel);
                for (const el of els) {
                    const data = extractElement(el);
                    if (data) results.push(data);
                }
            } catch(e) {}
        }

        return results;
    }""")

    # Filter to only visible elements and sort by position
    visible_elements = [e for e in elements_data if e.get('isVisible') and e.get('boundingBox')]
    visible_elements.sort(key=lambda e: (e['boundingBox']['y'], e['boundingBox']['x']))

    print(f"[5/5] Found {len(visible_elements)} visible interactive elements")

    # Take full page screenshot
    page.screenshot(path='data/screenshots/login_page_full.png', full_page=True)
    print("Screenshot saved: data/screenshots/login_page_full.png")

    # Save analysis
    analysis = {
        'url': page.url,
        'title': page.title(),
        'visible_elements': visible_elements,
        'element_count': len(visible_elements),
        'page_structure': {
            'forms': len([e for e in visible_elements if e['tag'] == 'form']),
            'inputs': len([e for e in visible_elements if e['tag'] == 'input']),
            'buttons': len([e for e in visible_elements if e['tag'] == 'button']),
            'links': len([e for e in visible_elements if e['tag'] == 'a']),
        }
    }

    import os
    os.makedirs('data/page_snapshots', exist_ok=True)
    os.makedirs('data/screenshots', exist_ok=True)

    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(analysis, f, ensure_ascii=False, indent=2)

    print(f"\nAnalysis saved: {OUTPUT_FILE}")
    print(f"\n=== Key Interactive Elements ===")
    for el in visible_elements[:30]:
        css = el.get('cssSelector', 'N/A')
        text = el.get('text', '')
        tag = el.get('tag', '')
        bb = el.get('boundingBox', {})
        print(f"  [{tag}] {css:50s} | text: {text[:40]:40s} | @ ({bb.get('x',0)},{bb.get('y',0)})")

    browser.close()
