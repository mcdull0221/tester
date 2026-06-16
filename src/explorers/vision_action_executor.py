"""Translates VL model intent into Playwright page actions with smart matching."""
from __future__ import annotations
import re
from loguru import logger


class VisionActionExecutor:
    """Execute actions on a Playwright page based on VL model decisions.

    Handles generic VL descriptions by smart-matching to actual DOM elements.
    """

    def __init__(self, page):
        self._page = page

    def execute_action(self, action: dict) -> dict:
        action_type = action.get("action", "")
        target = action.get("target", "")
        value = action.get("value", "")

        try:
            if action_type == "click":
                return self._do_click(target)
            elif action_type == "fill":
                return self._do_fill(target, value)
            elif action_type == "select":
                return self._do_select(target, value)
            elif action_type == "navigate":
                return self._do_click(target)
            elif action_type == "back":
                self._page.go_back()
                self._page.wait_for_timeout(2000)
                return {"success": True, "action": "back"}
            elif action_type == "stop":
                return {"success": True, "action": "stop", "reason": "exploration complete"}
            else:
                return {"success": False, "error": f"Unsupported action: {action_type}"}
        except Exception as e:
            logger.error(f"[ActionExecutor] {action_type} failed: {e}")
            return {"success": False, "error": str(e)[:200]}

    # ── Smart element finder ──────────────────────────────────────

    def _smart_find_clickable(self, target: str) -> list[dict]:
        """Find all clickable elements matching a generic description.

        Returns list of {element_text, score, method} sorted by relevance.
        Skips header/nav/top-bar elements to avoid clicking global search.
        """
        results = []
        normalized = self._normalize(target)
        keywords = self._extract_keywords(target)

        # Get all visible interactive elements, excluding header/nav
        elements = self._page.evaluate("""() => {
            const result = [];
            const selectors = 'button, a, span[class*="link"], span[style*="cursor: pointer"], div[role="button"], .vxe-cell a, .vxe-cell span';
            document.querySelectorAll(selectors).forEach(el => {
                if (el.offsetParent === null && el.tagName !== 'BODY') return;
                if (el.offsetWidth === 0 && el.offsetHeight === 0) return;

                // Skip header/nav/top-bar elements
                const parent = el.closest('header, nav, [class*="header"], [class*="layout-header"], [class*="top-bar"], [class*="logo"]');
                if (parent) return;

                const text = el.innerText?.trim() || '';
                const placeholder = el.getAttribute('placeholder') || '';
                const ariaLabel = el.getAttribute('aria-label') || '';
                const title = el.getAttribute('title') || '';
                const tag = el.tagName;
                const classes = el.className?.toString()?.substring(0, 80) || '';
                if (text || placeholder || ariaLabel || title) {
                    result.push({text, placeholder, ariaLabel, title, tag, classes});
                }
            });
            return result;
        }""")

        for el in elements:
            score = self._match_score(target, normalized, keywords, el)
            if score > 0:
                results.append({"element": el, "score": score})

        results.sort(key=lambda x: x["score"], reverse=True)
        return results

    def _smart_find_fillable(self, target: str) -> list[dict]:
        """Find all fillable inputs matching a generic description."""
        results = []
        normalized = self._normalize(target)
        keywords = self._extract_keywords(target)

        elements = self._page.evaluate("""() => {
            const result = [];
            document.querySelectorAll('input:not([type="hidden"]):not([type="checkbox"]):not([type="radio"]), textarea').forEach(el => {
                if (el.offsetParent === null) return;
                const placeholder = el.getAttribute('placeholder') || '';
                const name = el.getAttribute('name') || '';
                const ariaLabel = el.getAttribute('aria-label') || '';
                const id = el.id || '';
                // Get label text
                let label = '';
                const formItem = el.closest('.ant-form-item, .vxe-form-item, [class*="form-item"]');
                if (formItem) {
                    const labelEl = formItem.querySelector('label, [class*="label"]');
                    if (labelEl) label = labelEl.innerText?.trim() || '';
                }
                result.push({placeholder, name, ariaLabel, id, label, tag: el.tagName});
            });
            return result;
        }""")

        for el in elements:
            score = self._match_score(target, normalized, keywords, el)
            if score > 0:
                results.append({"element": el, "score": score})

        results.sort(key=lambda x: x["score"], reverse=True)
        return results

    def _normalize(self, text: str) -> str:
        """Normalize text: remove suffixes, spaces, special chars."""
        # Remove common suffixes
        text = re.sub(r'(按钮|链接|输入框|文本框|下拉框|菜单|选择器|选择|字段|图标|功能)$', '', text)
        # Remove "第一行的", "表格中的" etc.
        text = re.sub(r'^(第一行[的的]?|表格[中]?[的的]?|列表[中]?[的的]?|操作列[中]?[的的]?|页面[底部顶部]?[的的]?)', '', text)
        text = re.sub(r'^(点击|选择|填写|输入|打开|查看)', '', text)
        # Remove spaces and special chars
        text = text.replace('\u3000', '').replace(' ', '').strip()
        return text

    def _extract_keywords(self, target: str) -> list[str]:
        """Extract meaningful keywords from a description."""
        # Remove action verbs and common words
        cleaned = re.sub(r'(点击|选择|填写|输入|打开|查看|测试|功能|验证|按钮|链接|输入框|的|和|与|在|到|第|行|列|操作|表格|列表|页面|搜索|翻页|下一页|上一页|第一页|最后一页)', '', target)
        # Split into keywords
        keywords = [k for k in re.split(r'[,，、/\s]+', cleaned) if len(k) >= 1]
        return keywords

    def _match_score(self, original: str, normalized: str, keywords: list[str], element: dict) -> float:
        """Score how well an element matches the target description."""
        score = 0.0

        # Check various element text fields
        for field in ["text", "placeholder", "ariaLabel", "title", "label", "name"]:
            el_text = element.get(field, "")
            if not el_text:
                continue
            el_norm = self._normalize(el_text)

            # Exact match
            if normalized == el_norm:
                score += 100
            # Normalized contains
            elif normalized in el_norm or el_norm in normalized:
                score += 50
            # Keyword match
            for kw in keywords:
                if kw in el_norm or kw in el_text:
                    score += 20
                # Partial keyword match
                if len(kw) >= 2 and (kw[:2] in el_norm or kw[:2] in el_text):
                    score += 5

        # Bonus for specific element types
        if element.get("tag") == "BUTTON":
            score += 2
        elif element.get("tag") == "INPUT":
            score += 3  # Prefer inputs for fill actions

        return score

    # ── Action implementations ────────────────────────────────────

    def _do_click(self, target: str) -> dict:
        # Strategy 1: Direct getByText (skip header elements)
        clean = re.sub(r'(按钮|链接|输入框|下拉框|菜单)$', '', target).strip()
        loc = self._page.get_by_text(clean, exact=False)
        if loc.count() > 0:
            # Filter out header elements
            for i in range(loc.count()):
                el = loc.nth(i)
                is_header = el.evaluate("""e => {
                    const h = e.closest('header, nav, [class*="header"], [class*="layout-header"], [class*="top-bar"]');
                    return h !== null;
                }""")
                if not is_header:
                    el.click()
                    self._page.wait_for_timeout(1500)
                    return {"success": True, "action": "click", "target": target}

        # Strategy 2: Smart find (already excludes header)
        matches = self._smart_find_clickable(target)
        if matches:
            best = matches[0]
            el = best["element"]
            text = el.get("text", "") or el.get("ariaLabel", "") or el.get("title", "")
            logger.info(f"[Executor] Smart match: '{target}' -> '{text}' (score={best['score']:.0f})")

            # Click via JS
            clicked = self._page.evaluate(f"""() => {{
                const els = document.querySelectorAll('button, a, span, div[role="button"], .vxe-cell a, .vxe-cell span');
                for (const el of els) {{
                    const t = (el.innerText || '').trim();
                    if (t === '{text.replace("'", "\\'")}' && el.offsetParent !== null) {{
                        el.click();
                        return true;
                    }}
                }}
                return false;
            }}""")
            if clicked:
                self._page.wait_for_timeout(1500)
                return {"success": True, "action": "click", "target": target, "method": "smart", "matched": text}

        # Strategy 3: Keyword extraction + JS search
        keywords = self._extract_keywords(target)
        for kw in keywords:
            if len(kw) < 2:
                continue
            clicked = self._page.evaluate(f"""() => {{
                const els = document.querySelectorAll('button, a, span, div[role="button"], .vxe-cell a, .vxe-cell span');
                for (const el of els) {{
                    const t = (el.innerText || '').replace(/\\s+/g, '');
                    if (t.includes('{kw}') && el.offsetParent !== null) {{
                        el.click();
                        return true;
                    }}
                }}
                return false;
            }}""")
            if clicked:
                self._page.wait_for_timeout(1500)
                return {"success": True, "action": "click", "target": target, "method": "keyword", "matched": kw}

        return {"success": False, "error": f"Cannot find element: {target}"}

    def _do_fill(self, target: str, value: str) -> dict:
        clean = re.sub(r'(输入框|文本框|字段)$', '', target).strip()

        # Strategy 1: Direct placeholder match
        loc = self._page.locator(f'input[placeholder*="{clean}"], textarea[placeholder*="{clean}"]').first
        if loc.is_visible():
            loc.fill(value)
            return {"success": True, "action": "fill", "target": target, "value": value}

        # Strategy 2: Label match
        loc = self._page.get_by_label(clean, exact=False)
        if loc.count() > 0:
            loc.first.fill(value)
            return {"success": True, "action": "fill", "target": target, "value": value}

        # Strategy 3: Smart find
        matches = self._smart_find_fillable(target)
        if matches:
            best = matches[0]
            el = best["element"]
            placeholder = el.get("placeholder", "")
            label = el.get("label", "")
            name = el.get("name", "")
            ident = placeholder or label or name
            logger.info(f"[Executor] Smart fill: '{target}' -> '{ident}' (score={best['score']:.0f})")

            # Fill via selector
            if placeholder:
                loc = self._page.locator(f'input[placeholder*="{placeholder}"], textarea[placeholder*="{placeholder}"]').first
                if loc.is_visible():
                    loc.fill(value)
                    return {"success": True, "action": "fill", "target": target, "value": value, "matched": placeholder}
            if name:
                loc = self._page.locator(f'input[name="{name}"], textarea[name="{name}"]').first
                if loc.is_visible():
                    loc.fill(value)
                    return {"success": True, "action": "fill", "target": target, "value": value, "matched": name}

        # Strategy 4: Fill first visible empty input
        keywords = self._extract_keywords(target)
        for kw in keywords:
            if len(kw) < 2:
                continue
            loc = self._page.locator(f'input[placeholder*="{kw}"], textarea[placeholder*="{kw}"]').first
            try:
                if loc.is_visible():
                    loc.fill(value)
                    return {"success": True, "action": "fill", "target": target, "value": value, "method": "keyword", "matched": kw}
            except:
                pass

        return {"success": False, "error": f"Cannot find input: {target}"}

    def _do_select(self, target: str, value: str) -> dict:
        clean = re.sub(r'(下拉框|选择器|选择|筛选)$', '', target).strip()

        # Strategy 1: Direct select by value
        try:
            opt = self._page.locator(f'.ant-select-item:has-text("{value}")').first
            if opt.is_visible():
                opt.click()
                self._page.wait_for_timeout(300)
                return {"success": True, "action": "select", "target": target, "value": value, "method": "direct"}
        except:
            pass

        # Strategy 2: Find select by label, click, then select option
        selects = self._page.locator('.ant-select')
        for i in range(selects.count()):
            try:
                parent_text = selects.nth(i).evaluate("e => e.closest('label, .ant-form-item, .vxe-form-item')?.innerText || ''")
                if clean in parent_text or target in parent_text:
                    selects.nth(i).click()
                    self._page.wait_for_timeout(500)
                    opt = self._page.locator(f'.ant-select-item:has-text("{value}")').first
                    if opt.is_visible():
                        opt.click()
                        self._page.wait_for_timeout(300)
                        return {"success": True, "action": "select", "target": target, "value": value}
            except:
                pass

        # Strategy 3: Try vxe-table select
        selects_vxe = self._page.locator('.vxe-header--column .ant-select, .vxe-body--column .ant-select')
        for i in range(selects_vxe.count()):
            try:
                selects_vxe.nth(i).click()
                self._page.wait_for_timeout(500)
                opt = self._page.locator(f'.ant-select-item:has-text("{value}")').first
                if opt.is_visible():
                    opt.click()
                    self._page.wait_for_timeout(300)
                    return {"success": True, "action": "select", "target": target, "value": value, "method": "vxe"}
            except:
                pass

        return {"success": False, "error": f"Cannot select '{value}' in '{target}'"}
