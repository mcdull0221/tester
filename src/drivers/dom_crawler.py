"""DOM-first page element crawler — Phase 6.

Replaces the VL-coordinate-first approach of VisionCrawler with a DOM-first
strategy:
  1. Deep DOM scan extracts ALL interactive elements with full attributes,
     parent chain, page region, and bounding box.
  2. Multi-strategy selector generation produces 3-5 independent selectors
     per element (id, data-testid, aria-label, role+text, scoped text, etc.)
  3. Snapshot anchors are captured for self-healing reference.
  4. Optional VL model validation layer (coordinates from DOM, not VL).
  5. Entries are stored in POKB with fallback_selectors + page_region + anchor.

Usage:
    crawler = DOMCrawler(pokb=pokb, login_manager=lm)
    entries = crawler.crawl_page(url, page_name="点位管理")
    # entries are auto-inserted into POKB; also returned for inspection
"""

from __future__ import annotations

import json
import re
import time
from typing import Any

from playwright.sync_api import sync_playwright, Page, Browser
from loguru import logger

from src.drivers.pokb import PageObjectKB


# ── Deep DOM scan JavaScript ─────────────────────────────────────────────

_DEEP_SCAN_JS = """
(() => {
    const results = [];

    // 1. Build candidate set from all interactive selectors
    const sels = [
        'button', 'a[href]', 'input', 'select', 'textarea',
        '[role="button"]', '[role="tab"]', '[role="menuitem"]',
        '[role="checkbox"]', '[role="combobox"]', '[role="textbox"]',
        '[role="link"]', '[role="radio"]', '[role="switch"]',
        '[role="treeitem"]', '[role="option"]', '[role="spinbutton"]',
        '[role="searchbox"]', '[role="slider"]',
        '[onclick]', '[tabindex]:not([tabindex="-1"])',
        'label[for]', '[data-testid]',
    ];
    const candidates = new Set();
    for (const sel of sels) {
        try {
            document.querySelectorAll(sel).forEach(el => candidates.add(el));
        } catch(e) { /* ignore invalid selectors */ }
    }

    // Helper: get only direct text nodes (not nested children)
    function getDirectText(el) {
        let text = '';
        for (const node of el.childNodes) {
            if (node.nodeType === Node.TEXT_NODE) {
                text += node.textContent.trim();
            }
        }
        return text.slice(0, 80);
    }

    // Helper: detect page region by walking parent chain
    function detectRegion(el) {
        let node = el;
        for (let i = 0; i < 12 && node && node !== document.body; i++) {
            const tag = (node.tagName || '').toLowerCase();
            const cls = String(node.className || '');
            const role = node.getAttribute ? (node.getAttribute('role') || '') : '';

            if (tag === 'aside' || tag === 'nav' ||
                cls.includes('sidebar') || cls.includes('sider') ||
                cls.includes('vben-menu') || cls.includes('ant-layout-sider') ||
                cls.includes('layout-sider'))
                return 'sidebar';
            if (tag === 'header' || role === 'banner' ||
                cls.includes('ant-layout-header') || cls.includes('page-header'))
                return 'header';
            if (tag === 'footer' || role === 'contentinfo')
                return 'footer';
            if (tag === 'dialog' || role === 'dialog' ||
                cls.includes('ant-modal') || cls.includes('modal-wrap') ||
                cls.includes('ant-modal-wrap'))
                return 'modal';
            if (cls.includes('ant-drawer') || cls.includes('drawer'))
                return 'drawer';
            node = node.parentElement;
        }
        return 'main';
    }

    // Helper: get parent chain (up to 5 levels)
    function getParentChain(el, depth) {
        const chain = [];
        let node = el.parentElement;
        for (let i = 0; i < depth && node && node !== document.body; i++) {
            const c = String(node.className || '');
            chain.push({
                tag: node.tagName.toLowerCase(),
                id: node.id || '',
                classes: (c ? c.split(/\\s+/) : []).slice(0, 3),
                role: node.getAttribute ? (node.getAttribute('role') || '') : '',
            });
            node = node.parentElement;
        }
        return chain;
    }

    // 2. Scan each candidate
    for (const el of candidates) {
        // Visibility check via bounding rect (not jQuery :visible)
        const rect = el.getBoundingClientRect();
        if (rect.width < 1 || rect.height < 1) continue;
        if (rect.bottom < 0 || rect.top > window.innerHeight) continue;
        if (rect.right < 0 || rect.left > window.innerWidth) continue;

        // Visibility via computed style
        const style = window.getComputedStyle(el);
        if (style.display === 'none' || style.visibility === 'hidden') continue;
        if (parseFloat(style.opacity) < 0.01) continue;

        // Extract attributes
        const id = el.id || '';
        const testId = (el.dataset && el.dataset.testid) || '';
        const ariaLabel = el.getAttribute('aria-label') || '';
        const placeholder = el.getAttribute('placeholder') || '';
        const title = el.title || '';
        const name = el.name || '';
        const role = el.getAttribute('role') || '';
        const href = el.href || '';
        const tag = el.tagName.toLowerCase();
        const type = el.type || '';
        const disabled = !!el.disabled;

        // Text extraction
        const directText = getDirectText(el);
        const fullText = (el.textContent || '').trim().slice(0, 80);

        // Element type classification
        let elemType = 'button';
        if (tag === 'input') {
            elemType = (type === 'checkbox') ? 'checkbox'
                     : (type === 'radio')    ? 'checkbox'
                     : 'input';
        } else if (tag === 'select') {
            elemType = 'select';
        } else if (tag === 'textarea') {
            elemType = 'input';
        } else if (tag === 'a') {
            elemType = 'link';
        }

        // Classes (filter noise)
        const cls = (el.className && typeof el.className === 'string')
            ? el.className.split(/\\s+/).filter(c => c && c.length < 40)
            : [];

        const region = detectRegion(el);
        const parentChain = getParentChain(el, 5);

        results.push({
            tag,
            id,
            testId,
            ariaLabel,
            placeholder,
            title,
            name,
            role,
            href,
            type,
            disabled,
            elemType,
            directText,
            fullText,
            classes: cls,
            region,
            parentChain,
            bbox: { x: Math.round(rect.x), y: Math.round(rect.y),
                    w: Math.round(rect.width), h: Math.round(rect.height) },
            cx: Math.round(rect.x + rect.width / 2),
            cy: Math.round(rect.y + rect.height / 2),
        });
    }
    return results;
})()
"""

# ── Snapshot anchor capture JS ──────────────────────────────────────────

_SNAPSHOT_ANCHOR_JS = """
([cx, cy]) => {
    const el = document.elementFromPoint(cx, cy);
    if (!el || el === document.body || el === document.documentElement) return '';

    // Capture element's outer HTML (truncated) + parent tag
    const snippet = el.outerHTML ? el.outerHTML.slice(0, 500) : '';
    const parent = el.parentElement;
    if (parent && parent !== document.body) {
        return parent.tagName.toLowerCase() + '>' + snippet;
    }
    return snippet;
}
"""


class DOMCrawler:
    """DOM-first page element crawler.

    Scans the DOM comprehensively, generates multi-strategy selectors per
    element, captures snapshot anchors, and stores results in POKB.
    """

    def __init__(self, pokb: PageObjectKB, *,
                 headless: bool = True,
                 viewport_width: int = 1920,
                 viewport_height: int = 1080,
                 browser_type: str = "chromium",
                 login_manager=None,
                 max_elements: int = 200):
        self.pokb = pokb
        self._headless = headless
        self._viewport = {'width': viewport_width, 'height': viewport_height}
        self._browser_type = browser_type
        self._login_manager = login_manager
        self._max_elements = max_elements

    # ── Public API ──────────────────────────────────────────────

    def crawl_page(self, url: str, *, page_name: str = "",
                   save: bool = True) -> list[dict]:
        """Crawl a single page and return POKB-compatible entries.

        Args:
            url: Full URL to crawl.
            page_name: Human-readable name (inferred from URL if empty).
            save: If True, auto-insert entries into POKB.

        Returns:
            List of POKB entry dicts (ready for batch_insert).
        """
        from src.drivers.web_driver import WebTestRunner

        if not page_name:
            page_name = WebTestRunner._infer_page_name(url)
        page_key = WebTestRunner._page_key(url)

        logger.info(f"[DOMCrawler] 开始爬取: {page_name} ({url})")

        with sync_playwright() as pw:
            browser = self._launch_browser(pw)
            try:
                context = self._create_context(browser)
                page = context.new_page()
                page.set_viewport_size(self._viewport)

                try:
                    page.goto(url, wait_until='load', timeout=30000)
                    # Wait for SPA to finish rendering
                    page.wait_for_timeout(3000)
                    # Additional wait for Ant Design/Vben to finish animations
                    page.wait_for_load_state('domcontentloaded')
                except Exception as e:
                    logger.warning(f"[DOMCrawler] 页面加载异常: {e}")
                    # Continue anyway — partial scan is better than nothing

                # Maximize: set viewport to full available screen size
                try:
                    page.evaluate("() => { window.moveTo(0, 0); }")
                except Exception:
                    pass  # headless mode doesn't support window.moveTo

                entries = self._crawl_current_page(page, page_key, page_name)

            finally:
                context.close()
                browser.close()

        if save and entries:
            self.pokb.batch_insert(entries)
            logger.info(f"[DOMCrawler] 已保存 {len(entries)} 个元素到 POKB")

        return entries

    def crawl_with_auth(self, url: str, *, page_name: str = "",
                        save: bool = True) -> list[dict]:
        """Crawl with login_manager authentication.

        Similar to crawl_page but authenticates first via LoginManager.
        """
        from src.drivers.web_driver import WebTestRunner

        if not page_name:
            page_name = WebTestRunner._infer_page_name(url)
        page_key = WebTestRunner._page_key(url)

        logger.info(f"[DOMCrawler] 开始爬取(认证): {page_name} ({url})")

        with sync_playwright() as pw:
            browser = self._launch_browser(pw)
            try:
                auth_state = None
                if self._login_manager and self._login_manager.is_configured():
                    auth_state = self._login_manager.ensure_authenticated(browser)

                context_kwargs: dict = {"viewport": self._viewport}
                if auth_state:
                    context_kwargs["storage_state"] = auth_state
                context = browser.new_context(**context_kwargs)
                page = context.new_page()

                try:
                    page.goto(url, wait_until='load', timeout=30000)
                    page.wait_for_timeout(3000)
                    page.wait_for_load_state('domcontentloaded')
                except Exception as e:
                    logger.warning(f"[DOMCrawler] 页面加载异常: {e}")

                entries = self._crawl_current_page(page, page_key, page_name)

            finally:
                try:
                    context.close()
                except Exception:
                    pass
                browser.close()

        if save and entries:
            self.pokb.batch_insert(entries)
            logger.info(f"[DOMCrawler] 已保存 {len(entries)} 个元素到 POKB")

        return entries

    # ── Core crawl ──────────────────────────────────────────────

    def _crawl_current_page(self, page: Page, page_key: str,
                            page_name: str) -> list[dict]:
        """Run DOM scan on the current page and build POKB entries."""
        # Step 1: Deep DOM scan
        raw_elements = self._deep_dom_scan(page)
        logger.info(f"[DOMCrawler] DOM 扫描发现 {len(raw_elements)} 个交互元素")

        # Step 2: Accessibility tree enrichment
        a11y_map = self._extract_accessibility_tree(page)
        if a11y_map:
            logger.info(f"[DOMCrawler] 无障碍树: {len(a11y_map)} 个交互节点")

        # Step 3: Merge a11y data into DOM scan results
        merged = self._merge_a11y_data(raw_elements, a11y_map)

        # Step 4: Deduplicate by (region, text, tag)
        deduped = self._deduplicate_elements(merged)
        logger.info(f"[DOMCrawler] 去重后: {len(deduped)} 个唯一元素")

        # Step 5: Limit to max_elements
        if len(deduped) > self._max_elements:
            logger.warning(
                f"[DOMCrawler] 元素数量 {len(deduped)} > {self._max_elements}，"
                f"截取前 {self._max_elements} 个"
            )
            deduped = deduped[:self._max_elements]

        # Step 6: Generate multi-strategy selectors + snapshot anchors
        entries = []
        for elem in deduped:
            selectors = self._generate_multi_selectors(elem)
            if not selectors:
                continue

            primary = selectors[0]
            fallbacks = selectors[1:]

            # Capture snapshot anchor
            anchor = ""
            try:
                anchor = page.evaluate(
                    _SNAPSHOT_ANCHOR_JS,
                    [elem['cx'], elem['cy']]
                ) or ""
            except Exception:
                pass

            # Build display name
            display_name = self._build_element_name(elem)

            entry = {
                'page_url': page_key,
                'page_name': page_name,
                'element_name': display_name,
                'element_type': elem.get('elemType', 'button'),
                'primary_selector': primary,
                'fallback_selectors': fallbacks,
                'locator_strategy': 'dom_crawler',
                'source': 'dom_crawler',
                'snapshot_anchor': anchor[:500] if anchor else None,
                'remark': json.dumps({
                    'region': elem.get('region', 'main'),
                    'bbox': elem.get('bbox', {}),
                    'parent_chain': elem.get('parent_chain', [])[:3],
                    'tag': elem.get('tag', ''),
                    'a11y_role': elem.get('a11y_role', ''),
                    'a11y_name': elem.get('a11y_name', ''),
                }, ensure_ascii=False),
            }
            entries.append(entry)

        # Step 7: Summary
        regions = {}
        for e in entries:
            try:
                remark = json.loads(e.get('remark', '{}'))
                r = remark.get('region', 'unknown')
            except Exception:
                r = 'unknown'
            regions[r] = regions.get(r, 0) + 1
        logger.info(f"[DOMCrawler] 区域分布: {regions}")

        return entries

    # ── Deep DOM scan ───────────────────────────────────────────

    def _deep_dom_scan(self, page: Page) -> list[dict]:
        """Run the deep DOM scan JavaScript and return element list."""
        try:
            results = page.evaluate(_DEEP_SCAN_JS)
            return results if isinstance(results, list) else []
        except Exception as e:
            logger.error(f"[DOMCrawler] DOM 扫描失败: {e}")
            return []

    # ── Accessibility tree ──────────────────────────────────────

    def _extract_accessibility_tree(self, page: Page) -> list[dict]:
        """Extract interactive nodes from Playwright accessibility tree."""
        try:
            snapshot = page.accessibility.snapshot()
            if not snapshot:
                return []
            nodes: list[dict] = []
            self._walk_a11y(snapshot, nodes, depth=0)
            return nodes
        except Exception as e:
            logger.debug(f"[DOMCrawler] 无障碍树提取失败: {e}")
            return []

    def _walk_a11y(self, node: dict, results: list, depth: int):
        """Recursively walk a11y tree, collect interactive nodes."""
        interactive_roles = {
            'button', 'link', 'textbox', 'checkbox', 'radio',
            'combobox', 'menuitem', 'tab', 'switch', 'option',
            'spinbutton', 'searchbox', 'slider',
        }
        role = node.get('role', '')
        name = node.get('name', '')

        if role in interactive_roles:
            results.append({
                'a11y_role': role,
                'a11y_name': name,
                'a11y_description': node.get('description', ''),
                'a11y_level': depth,
            })

        for child in node.get('children', []):
            self._walk_a11y(child, results, depth + 1)

    def _merge_a11y_data(self, dom_elements: list[dict],
                         a11y_nodes: list[dict]) -> list[dict]:
        """Merge accessibility tree data into DOM scan results.

        For each DOM element, try to find a matching a11y node by name
        and attach its a11y role/name for richer selector generation.
        """
        if not a11y_nodes:
            return dom_elements

        # Build a lookup from a11y name → a11y node
        a11y_by_name: dict[str, dict] = {}
        for node in a11y_nodes:
            name = node.get('a11y_name', '').strip()
            if name:
                a11y_by_name[name] = node

        for elem in dom_elements:
            # Try matching by aria-label first, then by text content
            for candidate_name in [elem.get('ariaLabel', ''),
                                   elem.get('directText', ''),
                                   elem.get('fullText', '')]:
                candidate_name = candidate_name.strip()
                if candidate_name and candidate_name in a11y_by_name:
                    a11y = a11y_by_name[candidate_name]
                    elem['a11y_role'] = a11y['a11y_role']
                    elem['a11y_name'] = a11y['a11y_name']
                    break

        return dom_elements

    # ── Deduplication ───────────────────────────────────────────

    def _deduplicate_elements(self, elements: list[dict]) -> list[dict]:
        """Deduplicate elements by (region, tag, primary text).

        Unlike the old VisionCrawler which deduped by text only, this
        preserves same-text elements in different regions (e.g., two
        "确定" buttons in main vs modal).
        """
        seen: set[str] = set()
        result: list[dict] = []

        for elem in elements:
            region = elem.get('region', 'main')
            tag = elem.get('tag', '')
            text = (elem.get('directText', '') or
                    elem.get('ariaLabel', '') or
                    elem.get('placeholder', '') or
                    elem.get('fullText', ''))[:40]

            # Build dedup key: region + tag + text
            key = f"{region}|{tag}|{text}"
            if key in seen:
                continue
            seen.add(key)
            result.append(elem)

        return result

    # ── Multi-strategy selector generation ──────────────────────

    def _generate_multi_selectors(self, elem: dict) -> list[str]:
        """Generate multiple independent selectors for an element.

        Priority (most stable → least stable):
        1. #id
        2. [data-testid="..."]
        3. [aria-label="..."]
        4. role + has-text (Playwright getByRole equivalent)
        5. tag + has-text (for buttons/links)
        6. [name="..."]
        7. [placeholder*="..."]
        8. Scoped: parent region + tag + has-text
        9. Structural: tag.class1.class2
        """
        selectors: list[str] = []
        tag = elem.get('tag', '')
        text = (elem.get('directText', '') or
                elem.get('ariaLabel', '') or
                elem.get('placeholder', '') or
                elem.get('fullText', '')).strip()

        # Strategy 1: ID
        elem_id = elem.get('id', '')
        if elem_id and not self._is_dynamic_id(elem_id):
            selectors.append(f"#{_css_escape(elem_id)}")

        # Strategy 2: data-testid
        test_id = elem.get('testId', '')
        if test_id:
            selectors.append(f'[data-testid="{_attr_escape(test_id)}"]')

        # Strategy 3: aria-label
        aria = elem.get('ariaLabel', '').strip()
        if aria and len(aria) > 1:
            selectors.append(f'[aria-label="{_attr_escape(aria)}"]')

        # Strategy 4: Role + text
        role = elem.get('role', '') or self._tag_to_role(tag)
        clean_text = self._clean_for_selector(text)
        if role and clean_text:
            selectors.append(f'[role="{role}"]:has-text("{clean_text}")')

        # Strategy 5: Tag + text
        if clean_text and tag in ('button', 'a', 'span', 'div', 'li'):
            selectors.append(f'{tag}:has-text("{clean_text}")')

        # Strategy 6: name attribute
        name_attr = elem.get('name', '')
        if name_attr:
            selectors.append(f'[name="{_attr_escape(name_attr)}"]')

        # Strategy 7: placeholder
        placeholder = elem.get('placeholder', '').strip()
        if placeholder and tag in ('input', 'textarea'):
            ph = placeholder[:30]
            selectors.append(f'input[placeholder*="{_attr_escape(ph)}"]')

        # Strategy 8: Scoped selector (region-aware)
        region = elem.get('region', 'main')
        if clean_text and region == 'main':
            scopes = ['main', '[role="main"]', '.ant-layout-content',
                      '.page-content']
            for scope in scopes:
                selectors.append(f'{scope} {tag}:has-text("{clean_text}")')

        # Strategy 9: Structural (class-based, least stable)
        classes = elem.get('classes', [])
        if classes:
            short = [c for c in classes if len(c) < 30][:2]
            if short:
                cls_sel = '.' + '.'.join(short)
                selectors.append(f'{tag}{cls_sel}')

        # Deduplicate while preserving order
        seen = set()
        unique: list[str] = []
        for s in selectors:
            if s not in seen:
                seen.add(s)
                unique.append(s)

        return unique[:5]  # Cap at 5 selectors

    # ── Element name builder ────────────────────────────────────

    def _build_element_name(self, elem: dict) -> str:
        """Build a human-readable element name for POKB storage."""
        text = (elem.get('directText', '') or
                elem.get('ariaLabel', '') or
                elem.get('placeholder', '') or
                elem.get('fullText', '')).strip()

        if not text:
            # Fallback: use tag + id or classes
            tag = elem.get('tag', 'element')
            elem_id = elem.get('id', '')
            if elem_id:
                return f"{tag}#{elem_id}"
            return tag

        # Map tag to Chinese suffix
        suffix_map = {
            'button': '按钮',
            'input': '输入框',
            'select': '下拉框',
            'textarea': '文本框',
            'a': '链接',
            'checkbox': '复选框',
            'radio': '单选框',
        }
        tag = elem.get('tag', '')
        elem_type = elem.get('elemType', 'button')
        suffix = suffix_map.get(elem_type, suffix_map.get(tag, ''))

        if suffix and not text.endswith(suffix):
            return f"{text}{suffix}"
        return text

    # ── Helpers ─────────────────────────────────────────────────

    @staticmethod
    def _is_dynamic_id(elem_id: str) -> bool:
        """Check if an ID looks auto-generated (e.g., 'el-input-123', 'vue-xxx')."""
        dynamic_patterns = [
            r'^el-[a-z]+-\d+',  # Element UI: el-input-123, el-select-456
            r'^el-\d+',         # Element UI numeric: el-1234
            r'^vue-\d+',        # Vue auto-generated
            r'^__v',            # Vue internal
            r'^ember\d+',       # Ember.js
            r'^[a-f0-9]{8,}$',  # Pure hex hash
            r'^ng-',            # Angular
        ]
        return any(re.match(p, elem_id) for p in dynamic_patterns)

    @staticmethod
    def _tag_to_role(tag: str) -> str:
        """Map HTML tag to ARIA role."""
        role_map = {
            'button': 'button',
            'a': 'link',
            'input': 'textbox',
            'select': 'combobox',
            'textarea': 'textbox',
            'option': 'option',
        }
        return role_map.get(tag, '')

    @staticmethod
    def _clean_for_selector(text: str) -> str:
        """Clean text for use in :has-text() selectors."""
        if not text:
            return ''
        # Strip quotes (all types) — use chr() to avoid encoding corruption
        # CJK: U+201C/U+201D left/right double, U+2018/U+2019 left/right single
        # CJK brackets: U+300C/U+300D corner brackets, U+300E/U+300F white corner
        quote_chars = (
            '"' + "'" + chr(0x201C) + chr(0x201D) + chr(0x2018) + chr(0x2019)
            + chr(0x300C) + chr(0x300D) + chr(0x300E) + chr(0x300F)
        )
        clean = text
        for q in quote_chars:
            clean = clean.replace(q, '')
        clean = clean.strip()
        # Strip icon prefixes (+, -, *, bullet, arrow, etc.)
        clean = re.sub(r'^[\+\-\*\s]+', '', clean)
        clean = re.sub(r'^[←-⇿℀-⅏]+', '', clean).strip()
        return clean[:40]

    def _launch_browser(self, pw) -> Browser:
        if self._browser_type == "edge":
            return pw.chromium.launch(channel="msedge", headless=self._headless)
        launcher = getattr(pw, self._browser_type, pw.chromium)
        return launcher.launch(headless=self._headless)

    def _create_context(self, browser: Browser):
        """Create browser context, optionally with auth state."""
        auth_state = None
        if self._login_manager and self._login_manager.is_configured():
            auth_state = self._login_manager.ensure_authenticated(browser)

        context_kwargs: dict = {"viewport": self._viewport}
        if auth_state:
            context_kwargs["storage_state"] = auth_state
        return browser.new_context(**context_kwargs)


# ── Utility functions ──────────────────────────────────────────────

def _css_escape(s: str) -> str:
    """Escape a string for use in CSS selectors."""
    return re.sub(r'([^\w\-])', r'\\\1', s)


def _attr_escape(s: str) -> str:
    """Escape a string for use in CSS attribute values."""
    return s.replace('"', '\\"').replace("'", "\\'")
