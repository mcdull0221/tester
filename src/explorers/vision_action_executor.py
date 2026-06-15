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
        loc = self._page.get_by_text(target, exact=False)
        if loc.count() > 0:
            loc.first.click()
            self._page.wait_for_timeout(1500)
            return {"success": True, "action": "click", "target": target}
        normalized = target.replace('\u3000', '').replace(' ', '')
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
        loc = self._page.locator(f'input[placeholder*="{target}"], textarea[placeholder*="{target}"]').first
        if loc.is_visible():
            loc.fill(value)
            return {"success": True, "action": "fill", "target": target, "value": value}
        loc = self._page.get_by_label(target, exact=False)
        if loc.count() > 0:
            loc.first.fill(value)
            return {"success": True, "action": "fill", "target": target, "value": value}
        return {"success": False, "error": f"Cannot find input: {target}"}

    def _do_select(self, target: str, value: str) -> dict:
        selects = self._page.locator('.ant-select')
        for i in range(selects.count()):
            try:
                parent_text = selects.nth(i).evaluate("e => e.closest('label, .ant-form-item')?.innerText || ''")
                if target in parent_text or not target:
                    selects.nth(i).click()
                    self._page.wait_for_timeout(500)
                    opt = self._page.locator(f'.ant-select-item:has-text("{value}")').first
                    if opt.is_visible():
                        opt.click()
                        self._page.wait_for_timeout(300)
                        return {"success": True, "action": "select", "target": target, "value": value}
            except:
                pass
        return {"success": False, "error": f"Cannot select '{value}' in '{target}'"}
