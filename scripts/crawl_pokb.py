"""POKB Element Crawler for Streamlit Platform (localhost:8501)

Scrapes all 13 pages of the smart-agent testing platform, extracts
interactive elements, and registers them in the Page Object Knowledge Base.

Usage:
    python scripts/crawl_pokb.py [--base-url http://localhost:8501]

    The Streamlit app must be running before executing this script.

Strategy:
    - Click sidebar navigation to reach each page
    - For each page, extract buttons, inputs, selects, links, checkboxes
    - Generate stable selectors (aria-label, text, placeholder — NOT Streamlit hash IDs)
    - Insert into POKB with page keys like /dashboard, /cases, etc.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

# Fix Windows console encoding for emoji output
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# Ensure project root is on path
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_PROJECT_ROOT))


# ── Page registry ──────────────────────────────────────────────

PAGE_REGISTRY = [
    {"key": "/dashboard",     "label": "📊 仪表板",     "cn": "仪表板"},
    {"key": "/cases",         "label": "📋 测试用例",   "cn": "测试用例"},
    {"key": "/execute",       "label": "▶️ 测试执行",   "cn": "测试执行"},
    {"key": "/plans",         "label": "📋 测试计划",   "cn": "测试计划"},
    {"key": "/executions",    "label": "📜 执行历史",   "cn": "执行历史"},
    {"key": "/defects",       "label": "🐛 缺陷追踪",   "cn": "缺陷追踪"},
    {"key": "/knowledge",     "label": "📚 知识库",     "cn": "知识库"},
    {"key": "/generation",    "label": "🤖 AI 生成",    "cn": "AI 生成"},
    {"key": "/analytics",     "label": "📈 趋势分析",   "cn": "趋势分析"},
    {"key": "/schedule",      "label": "⏰ 定时执行",   "cn": "定时执行"},
    {"key": "/reports",       "label": "📄 报告中心",   "cn": "报告中心"},
    {"key": "/settings",      "label": "⚙️ 系统设置",   "cn": "系统设置"},
    {"key": "/integrations",  "label": "🔗 外部集成",   "cn": "外部集成"},
]


def infer_element_name_from_text(text: str, tag: str) -> str:
    """Generate a human-readable element name from button/text content."""
    text = text.strip()
    if not text:
        return f"未命名{tag}"
    # Truncate long text
    if len(text) > 30:
        text = text[:30] + "…"
    return text


def build_stable_selectors(el_info: dict) -> list[str]:
    """Build stable CSS selectors for a Streamlit element.

    Streamlit generates dynamic hash-based class names and IDs,
    so we avoid those and use text/label/aria-based selectors.
    """
    selectors = []
    tag = el_info.get("tag", "")
    text = (el_info.get("text") or "").strip()
    aria_label = (el_info.get("aria_label") or "").strip()
    placeholder = (el_info.get("placeholder") or "").strip()
    input_type = (el_info.get("type") or "").strip()

    # aria-label is the most stable
    if aria_label:
        selectors.append(f'[{escape_css_string("aria-label")}="{escape_css_value(aria_label)}"]')

    # placeholder text
    if placeholder:
        selectors.append(f'[{escape_css_string("placeholder")}*="{escape_css_value(placeholder[:30])}"]')

    # Text content (for buttons, links, labels)
    if text and len(text) < 80:
        safe_text = escape_css_value(text)
        if tag == "button":
            selectors.append(f'button:has-text("{safe_text}")')
            # Also try element with role=button
            selectors.append(f'[role="button"]:has-text("{safe_text}")')
        elif tag == "a":
            selectors.append(f'a:has-text("{safe_text}")')
        elif tag in ("input", "textarea"):
            # For inputs, text might be a label
            selectors.append(f'input:has-text("{safe_text}")')
        elif tag == "select":
            pass  # Selects are handled differently
        else:
            # Generic text-based selector
            selectors.append(f'{tag}:has-text("{safe_text}")')

    # Input type-specific
    if tag == "input" and input_type:
        if aria_label:
            pass  # Already handled
        elif placeholder:
            pass  # Already handled
        else:
            selectors.append(f'input[type="{input_type}"]')

    return selectors


def escape_css_string(s: str) -> str:
    """Escape special characters in a CSS attribute name."""
    return s.replace('\\', '\\\\').replace('"', '\\"')


def escape_css_value(s: str) -> str:
    """Escape special characters in a CSS attribute value."""
    return s.replace('\\', '\\\\').replace('"', '\\"')


# ── Main Crawler ───────────────────────────────────────────────

def crawl_streamlit_app(base_url: str = "http://localhost:8501", *,
                        pokb_path: str = "data/pokb.db",
                        dry_run: bool = False,
                        pages: list[dict] | None = None) -> dict:
    """Crawl all Streamlit pages and register elements in POKB.

    Returns stats dict with counts per page.
    """
    from playwright.sync_api import sync_playwright
    from src.drivers.pokb import PageObjectKB

    if pages is None:
        pages = PAGE_REGISTRY

    pokb = PageObjectKB(pokb_path) if not dry_run else None
    stats = {"pages": 0, "elements": 0, "skipped": 0, "errors": 0}

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1920, "height": 1080})

        try:
            # Navigate to the app
            print(f"[*] 连接到 {base_url} ...")
            page.goto(base_url, wait_until="networkidle", timeout=30000)
            page.wait_for_timeout(2000)

            # Verify the app loaded
            title = page.title()
            print(f"[*] 页面标题: {title}")

            for entry in pages:
                page_key = entry["key"]
                page_cn = entry["cn"]
                label = entry["label"]

                print(f"\n{'='*60}")
                print(f"[ ] 爬取页面: {page_cn} ({page_key})")

                # Navigate to the page via sidebar radio
                try:
                    _navigate_to_page(page, label)
                    page.wait_for_timeout(1500)
                except Exception as e:
                    print(f"  [!] 导航失败: {e}")
                    stats["errors"] += 1
                    continue

                # Extract elements
                try:
                    elements = _extract_interactive_elements(page)
                    print(f"  [*] 发现 {len(elements)} 个交互元素")
                except Exception as e:
                    print(f"  [!] 提取元素失败: {e}")
                    stats["errors"] += 1
                    continue

                # Register in POKB
                registered = 0
                for el in elements:
                    element_name = el["element_name"]
                    element_type = el["element_type"]
                    text = el.get("text", "")
                    selectors = build_stable_selectors(el)

                    if not selectors:
                        stats["skipped"] += 1
                        continue

                    primary_selector = selectors[0]
                    fallback_selectors = selectors[1:6]  # Keep max 5 fallbacks

                    if dry_run:
                        print(f"    [DRY-RUN] {element_name} → {primary_selector}")
                        registered += 1
                    else:
                        try:
                            po_id = pokb.insert(
                                page_url=page_key,
                                page_name=page_cn,
                                element_name=element_name,
                                element_type=element_type,
                                primary_selector=primary_selector,
                                fallback_selectors=fallback_selectors,
                                locator_strategy="aria-label > text > placeholder",
                                source="auto_crawl",
                                remark=f"Text: {text[:100]}" if text else "",
                            )
                            registered += 1
                            print(f"    [+] {element_name} → {primary_selector} ({po_id})")
                        except Exception as e:
                            print(f"    [!] 注册失败 {element_name}: {e}")
                            stats["errors"] += 1

                stats["pages"] += 1
                stats["elements"] += registered
                print(f"  [✓] 注册 {registered} 个元素 (跳过 {stats['skipped']})")

        finally:
            browser.close()

    if pokb:
        pokb.close()

    return stats


def _navigate_to_page(page, label: str):
    """Click a sidebar navigation item by its label text."""
    # Streamlit sidebar radio buttons are <label> elements
    # First, find the sidebar
    sidebar = page.locator('[data-testid="stSidebar"]')
    if not sidebar.count():
        # Fallback: try clicking label directly
        page.locator(f'label:has-text("{label}")').first.click(timeout=5000)
        return

    # Click the radio label inside the sidebar
    sidebar.locator(f'label:has-text("{label}")').first.click(timeout=5000)


def _extract_interactive_elements(page) -> list[dict]:
    """Extract all interactive elements from the current page using JS.

    Returns list of dicts with: tag, text, aria_label, placeholder, type,
    element_name, element_type, and candidate selectors.
    """
    result = page.evaluate("""() => {
        const elements = [];

        // Skip Streamlit's own toolbar/header elements by their data-testid
        const SKIP_TESTIDS = new Set([
            'stToolbar', 'stToolbarActions', 'stMainMenu',
            'stDeployButton', 'stAppToolbar', 'stHeader',
            'stSidebarNav',
            'stBaseButton-header', 'stBaseButton-headerNoPadding',
            'stDecoration', 'collapsedControl',
        ]);

        // Skip Streamlit internal UI elements by text content
        const SKIP_TEXTS = [
            'keyboard_double_arrow_left', 'Deploy', 'Main menu',
            'Link to heading', 'Running', 'Stop', 'Rerun',
            'Clear', 'Print', 'Settings', 'About',
            'Report a bug', 'Get help', 'cloudUpload',
            'Show data', 'Fullscreen', 'Save snapshot',
            'Pan', 'Zoom in', 'Zoom out', 'Download',
            'View fullscreen', 'Made with',
            'Show/hide columns', 'Download as CSV', 'Search',
        ];

        // Skip elements whose aria-label starts with Streamlit helper text
        const SKIP_ARIA_PREFIXES = [
            'Help for ', 'Selected ',  // Streamlit tooltip and select display
        ];

        // Skip Streamlit internal class patterns
        const SKIP_CLASS_PATTERNS = [
            'stFileUploader', 'stDeployButton', 'stToolbarActions',
            'stMarkdown',  // read-only text, not interactive in a meaningful way
        ];

        // Query all interactive elements in the main content area
        const all = document.querySelectorAll(
            'button, a, input, select, textarea, ' +
            '[role="button"], [role="checkbox"], [role="radio"], ' +
            '[role="combobox"], [role="tab"], [role="menuitem"], [role="switch"]'
        );

        const seen = new Set();

        for (const el of all) {
            // Walk up to check if inside a skipped testid container
            let parent = el;
            let skip = false;
            while (parent && parent !== document.body) {
                const testid = parent.getAttribute('data-testid');
                if (testid && SKIP_TESTIDS.has(testid)) { skip = true; break; }
                parent = parent.parentElement;
            }
            if (skip) continue;

            // Skip hidden elements
            const rect = el.getBoundingClientRect();
            if (rect.width === 0 || rect.height === 0) continue;
            if (rect.bottom < -500 || rect.top > window.innerHeight + 500) continue;

            const tag = el.tagName ? el.tagName.toLowerCase() : '';
            const text = (el.textContent || '').trim().replace(/\\s+/g, ' ').substring(0, 80);
            const ariaLabel = (el.getAttribute('aria-label') || '').trim();
            const placeholder = (el.getAttribute('placeholder') || '').trim();
            const type = (el.getAttribute('type') || '').trim();
            const href = (el.getAttribute('href') || '').trim();
            const role = (el.getAttribute('role') || '').trim();
            const name = (el.getAttribute('name') || '').trim();
            const id = (el.getAttribute('id') || '').trim();
            const dataTestid = (el.getAttribute('data-testid') || '').trim();

            // Skip Streamlit's internal toolbar elements by text
            if (SKIP_TEXTS.some(t => text === t || ariaLabel === t)) continue;
            // Skip elements with Streamlit helper aria-labels
            if (SKIP_ARIA_PREFIXES.some(p => ariaLabel.startsWith(p))) continue;
            // Skip Streamlit internal class patterns
            const className = (el.className || '').toString();
            if (SKIP_CLASS_PATTERNS.some(p => className.includes(p))) continue;
            // Skip very short generic text that's likely internal
            if (tag === 'button' && text.length <= 2 && !ariaLabel) continue;

            // Build a unique dedup key
            const dedupKey = `${tag}|${ariaLabel}|${text.substring(0, 40)}|${dataTestid}`;
            if (seen.has(dedupKey)) continue;
            seen.add(dedupKey);

            // Determine element type for POKB
            let elType = tag;
            if (tag === 'input') {
                elType = type === 'checkbox' ? 'checkbox' :
                         type === 'radio' ? 'radio' :
                         type === 'file' ? 'file' : 'input';
            } else if (tag === 'a' && href) {
                elType = 'link';
            } else if (tag === 'button' || role === 'button') {
                elType = 'button';
            } else if (tag === 'select' || role === 'combobox' || role === 'listbox') {
                elType = 'select';
            } else if (role === 'tab') {
                elType = 'tab';
            }

            // Generate element name
            let elName = ariaLabel || text || placeholder || name || dataTestid;
            if (!elName && tag === 'a' && href) elName = href;
            if (!elName) elName = `${tag}_${elements.length}`;
            elName = elName.substring(0, 60);

            elements.push({
                tag, text, aria_label: ariaLabel, placeholder,
                type, href, role, name, id, data_testid: dataTestid,
                element_name: elName,
                element_type: elType
            });
        }

        return elements;
    }""")

    return result


# ── CLI ────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Crawl Streamlit app and register elements in POKB"
    )
    parser.add_argument("--base-url", default="http://localhost:8501",
                       help="Streamlit app URL (default: http://localhost:8501)")
    parser.add_argument("--pokb-path", default="data/pokb.db",
                       help="POKB database path (default: data/pokb.db)")
    parser.add_argument("--dry-run", action="store_true",
                       help="Preview only, do not write to POKB")
    parser.add_argument("--page", default="",
                       help="Crawl only a specific page (e.g. /dashboard)")
    args = parser.parse_args()

    # Filter pages if requested
    pages_to_crawl = PAGE_REGISTRY
    if args.page:
        page_key = args.page if args.page.startswith("/") else f"/{args.page}"
        pages_to_crawl = [p for p in PAGE_REGISTRY if p["key"] == page_key]
        if not pages_to_crawl:
            print(f"[!] 未找到页面: {args.page}")
            print(f"    可用页面: {[p['key'] for p in PAGE_REGISTRY]}")
            sys.exit(1)

    stats = crawl_streamlit_app(
        base_url=args.base_url,
        pokb_path=args.pokb_path,
        dry_run=args.dry_run,
        pages=pages_to_crawl,
    )

    print(f"\n{'='*60}")
    print(f"爬取完成:")
    print(f"  页面数: {stats['pages']}")
    print(f"  注册元素: {stats['elements']}")
    print(f"  跳过: {stats['skipped']}")
    print(f"  错误: {stats['errors']}")

    if args.dry_run:
        print("\n[DRY-RUN] 未写入数据库。移除 --dry-run 参数以实际注册。")


if __name__ == "__main__":
    main()
