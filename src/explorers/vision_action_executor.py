"""Translates VL model intent into Playwright page actions."""
from __future__ import annotations
from loguru import logger


class VisionActionExecutor:
    """Execute actions on a Playwright page based on VL model decisions."""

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

    def _do_click(self, target: str) -> dict:
        # Normalize: remove common suffixes like "按钮", "链接", "输入框"
        import re
        clean_target = re.sub(r'(按钮|链接|输入框|下拉框|菜单|链接)$', '', target).strip()

        # Try getByText with cleaned target
        loc = self._page.get_by_text(clean_target, exact=False)
        if loc.count() > 0:
            loc.first.click()
            self._page.wait_for_timeout(1500)
            return {"success": True, "action": "click", "target": target}

        # Try original target
        loc = self._page.get_by_text(target, exact=False)
        if loc.count() > 0:
            loc.first.click()
            self._page.wait_for_timeout(1500)
            return {"success": True, "action": "click", "target": target}

        # Fallback: JS click with normalized text
        normalized = clean_target.replace('\u3000', '').replace(' ', '')
        clicked = self._page.evaluate(f"""() => {{
            const els = document.querySelectorAll('button, a, span, div[role="button"]');
            for (const el of els) {{
                if (el.innerText && el.innerText.replace(/\\s+/g, '').includes('{normalized}') && el.offsetParent !== null) {{
                    el.click();
                    return true;
                }}
            }}
            return false;
        }}""")
        if clicked:
            self._page.wait_for_timeout(1500)
            return {"success": True, "action": "click", "target": target, "method": "js_fallback"}
        return {"success": False, "error": f"Cannot find element: {target}"}

    def _do_fill(self, target: str, value: str) -> dict:
        import re
        clean_target = re.sub(r'(输入框|文本框|字段)$', '', target).strip()

        # Try placeholder with cleaned target
        loc = self._page.locator(f'input[placeholder*="{clean_target}"], textarea[placeholder*="{clean_target}"]').first
        if loc.is_visible():
            loc.fill(value)
            return {"success": True, "action": "fill", "target": target, "value": value}

        # Try label
        loc = self._page.get_by_label(clean_target, exact=False)
        if loc.count() > 0:
            loc.first.fill(value)
            return {"success": True, "action": "fill", "target": target, "value": value}

        # Try original target
        loc = self._page.locator(f'input[placeholder*="{target}"], textarea[placeholder*="{target}"]').first
        if loc.is_visible():
            loc.fill(value)
            return {"success": True, "action": "fill", "target": target, "value": value}

        return {"success": False, "error": f"Cannot find input: {target}"}

    def _do_select(self, target: str, value: str) -> dict:
        import re
        clean_target = re.sub(r'(下拉框|选择器|选择)$', '', target).strip()

        selects = self._page.locator('.ant-select')
        for i in range(selects.count()):
            try:
                parent_text = selects.nth(i).evaluate("e => e.closest('label, .ant-form-item')?.innerText || ''")
                if clean_target in parent_text or target in parent_text or not target:
                    selects.nth(i).click()
                    self._page.wait_for_timeout(500)
                    opt = self._page.locator(f'.ant-select-item:has-text("{value}")').first
                    if opt.is_visible():
                        opt.click()
                        self._page.wait_for_timeout(300)
                        return {"success": True, "action": "select", "target": target, "value": value}
            except:
                pass

        # Fallback: try selecting by value directly
        try:
            opt = self._page.locator(f'.ant-select-item:has-text("{value}")').first
            if opt.is_visible():
                opt.click()
                self._page.wait_for_timeout(300)
                return {"success": True, "action": "select", "target": target, "value": value, "method": "fallback"}
        except:
            pass

        return {"success": False, "error": f"Cannot select '{value}' in '{target}'"}
