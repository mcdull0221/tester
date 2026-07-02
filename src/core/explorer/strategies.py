"""Exploration strategies — AI-driven via Midscene aiAct, with page-level state tracking."""
from __future__ import annotations
from collections import defaultdict


class ExplorationStrategy:
    """Base class for AI-driven exploration strategies."""

    def __init__(self, rule_engine=None):
        self._page_step_count: dict[str, int] = defaultdict(int)
        self._explored_tabs: dict[str, set] = defaultdict(set)
        self._page_instructions: dict[str, list[str]] = defaultdict(list)
        self._max_steps_per_page: int = 12
        self._rule_engine = rule_engine

    def decide(self, page_info: dict, visited_urls: set, visited_texts: set,
               step: int, url: str = "", requirements: dict | None = None) -> str | None:
        raise NotImplementedError

    def _format_requirements(self, requirements: dict | None) -> str:
        """Format requirements into a natural language context for the AI instruction."""
        if not requirements:
            return ""
        points = requirements.get("functional_points", [])
        criteria = requirements.get("acceptance_criteria", [])
        parts = []
        if points:
            parts.append(f"测试需求：{', '.join(points[:5])}")
        if criteria:
            parts.append(f"验收标准：{', '.join(criteria[:3])}")
        return "。".join(parts) + "。" if parts else ""

    def _track_page(self, url: str) -> int:
        self._page_step_count[url] += 1
        return self._page_step_count[url]

    def _track_tab(self, url: str, tab_name: str):
        self._explored_tabs[url].add(tab_name)

    def _get_unexplored_tabs(self, url: str, all_tabs: list[str]) -> list[str]:
        explored = self._explored_tabs.get(url, set())
        return [t for t in all_tabs if t not in explored]

    def _inject_rules(self, instruction: str, page_type: str, url: str = "") -> str:
        """Prepend historical rule context to instruction if available."""
        if not self._rule_engine:
            return instruction
        ctx = self._rule_engine.build_context_for_strategy(page_type, url)
        if ctx and len(ctx) < 150:
            return f"{ctx}\n\n推荐操作：{instruction}"
        return instruction


class DeepStrategy(ExplorationStrategy):
    """Depth-first: explore page deeply, then return to explore siblings."""

    def __init__(self, rule_engine=None):
        super().__init__(rule_engine=rule_engine)

    def decide(self, page_info, visited_urls, visited_texts, step, url="", requirements=None):
        page_type = page_info.get("page_type", "unknown")
        summary = str(page_info.get("page_summary", ""))
        steps_on_page = self._track_page(url)
        req_hint = self._format_requirements(requirements)
        page_key = f"{url}|{page_type}"

        # If we've exhausted this page, go back
        if steps_on_page >= self._max_steps_per_page:
            return "点击浏览器后退按钮，返回上一个页面。"

        # Login
        if "login" in page_type:
            return "在用户名输入框填入'admin'，密码输入框填入'admin'，然后点击登录按钮。"

        # List page: explore ALL interactive elements aggressively
        if any(k in page_type for k in ["list", "列表"]) or any(k in summary for k in ["列表", "list"]):
            key_elements = page_info.get("key_elements", [])

            # Collect ALL buttons, links, and action elements
            all_buttons = []
            for e in key_elements:
                text = e.get("text", "")
                etype = e.get("type", "")
                if not text:
                    continue
                # Include all buttons, links, tabs, actions
                if etype in ("button", "link", "tab", "action", "dropdown", "icon"):
                    all_buttons.append(text)
                # Also include elements that look like buttons (Chinese action words)
                elif any(kw in text for kw in ["编辑", "启用", "停用", "作废", "删除", "新增",
                                                 "创建", "发放", "查看", "详情", "操作", "导出",
                                                 "导入", "审批", "审核", "提交", "保存", "搜索",
                                                 "查询", "重置", "筛选", "批量", "下载", "上传"]):
                    all_buttons.append(text)

            # De-duplicate while preserving order
            seen = set()
            unique_buttons = []
            for b in all_buttons:
                if b not in seen:
                    seen.add(b)
                    unique_buttons.append(b)

            # Build action list: prioritize action buttons, then navigation, then general
            action_keywords = ["编辑", "启用", "停用", "作废", "删除", "新增", "创建",
                               "发放", "审批", "审核", "提交", "保存", "导出", "导入",
                               "批量", "下载", "上传", "手动"]
            nav_keywords = ["返回", "取消", "关闭"]

            list_actions = []
            # First: action buttons (most valuable for testing)
            for btn in unique_buttons:
                if any(kw in btn for kw in action_keywords):
                    list_actions.append(f"点击「{btn}」按钮，尝试操作。")
            # Second: other buttons (查看, 详情, etc.)
            for btn in unique_buttons:
                if btn not in [a.split("「")[1].split("」")[0] for a in list_actions if "「" in a]:
                    if not any(kw in btn for kw in nav_keywords):
                        list_actions.append(f"点击「{btn}」按钮。")
            # Third: search/filter
            inputs = [e.get("text", "") for e in key_elements
                      if e.get("type") in ("input", "search") and e.get("text")]
            if inputs:
                list_actions.append(f"在「{inputs[0]}」输入框中输入'测试'，然后点击搜索按钮。")
            # Last resort: scroll
            list_actions.append("向下滚动页面，查看更多列表数据。")

            used = self._page_instructions.get(page_key, [])
            for action in list_actions:
                if action not in used:
                    self._page_instructions[page_key].append(action)
                    return self._inject_rules(action, page_type, url)
            return "点击浏览器后退按钮，返回上一个页面。"

        # Detail page: explore tabs and buttons based on actual elements
        if any(k in page_type for k in ["detail", "详情"]) or any(k in summary for k in ["详情", "详情信息", "操作记录"]):
            key_elements = page_info.get("key_elements", [])

            # Find actual buttons and tabs from page elements
            buttons = [e.get("text", "") for e in key_elements
                       if e.get("type") in ("button", "link", "tab") and e.get("text")]
            tabs = [e.get("text", "") for e in key_elements
                    if e.get("type") in ("tab", "navigation_item") and e.get("text")]

            detail_actions = []
            # Click unexplored tabs
            for tab in tabs[:3]:
                detail_actions.append(f"点击「{tab}」标签页，查看不同内容。")
            # Click unexplored buttons
            for btn in buttons[:3]:
                if btn not in ["返回", "取消", "关闭"]:
                    detail_actions.append(f"点击「{btn}」按钮，尝试交互。")
            # Fallbacks
            if not detail_actions:
                detail_actions = [
                    "向下滚动页面，查看完整内容。",
                    "点击页面顶部的返回按钮，回到上一页。",
                ]

            used = self._page_instructions.get(page_key, [])
            for action in detail_actions:
                if action not in used:
                    self._page_instructions[page_key].append(action)
                    return self._inject_rules(action, page_type, url)
            return "点击浏览器后退按钮返回上一个页面，探索其他内容。"

        # Form page
        if any(k in page_type for k in ["form", "create", "表单"]) or any(k in summary for k in ["创建", "编辑", "表单"]):
            if steps_on_page <= 1:
                base = "在表单的第一个输入框中填入'测试活动'，然后点击'下一步'。"
                if req_hint:
                    base = f"{base}确保填写内容符合以下要求：{req_hint}"
                return self._inject_rules(base, page_type, url)
            else:
                return "点击浏览器后退按钮返回。"

        # Default: scroll
        return self._inject_rules("向下滚动页面查看更多内容。", page_type, url)


class BroadStrategy(ExplorationStrategy):
    """Breadth-first: visit every navigation entry, click all interactive elements."""

    def __init__(self, rule_engine=None):
        super().__init__(rule_engine=rule_engine)
        self._page_instructions: dict[str, list[str]] = defaultdict(list)

    def decide(self, page_info, visited_urls, visited_texts, step, url="", requirements=None):
        page_type = page_info.get("page_type", "unknown")
        summary = str(page_info.get("page_summary", ""))
        steps_on_page = self._track_page(url)
        page_key = f"{url}|{page_type}"

        if steps_on_page >= self._max_steps_per_page:
            return "点击浏览器后退按钮，返回上一个页面。"

        if "login" in page_type:
            return "在用户名输入框填入'admin'，密码输入框填入'admin'，然后点击登录按钮。"

        key_elements = page_info.get("key_elements", [])

        # Collect ALL interactive elements
        all_buttons = []
        for e in key_elements:
            text = e.get("text", "")
            etype = e.get("type", "")
            if not text:
                continue
            if etype in ("button", "link", "tab", "action", "menu item", "navigation_item", "dropdown"):
                all_buttons.append(text)
            elif any(kw in text for kw in ["编辑", "启用", "停用", "作废", "删除", "新增",
                                             "创建", "发放", "查看", "详情", "操作", "导出",
                                             "搜索", "查询", "重置", "筛选", "下载"]):
                all_buttons.append(text)

        # De-duplicate
        seen = set()
        unique_buttons = []
        for b in all_buttons:
            if b not in seen:
                seen.add(b)
                unique_buttons.append(b)

        # Build action list
        nav_keywords = ["返回", "取消", "关闭", "首页"]
        actions = []
        for btn in unique_buttons:
            if not any(kw in btn for kw in nav_keywords):
                actions.append(f"点击「{btn}」按钮。")

        # Fallback: scroll
        actions.append("向下滚动页面，查看更多内容。")

        used = self._page_instructions.get(page_key, [])
        for action in actions:
            if action not in used:
                self._page_instructions[page_key].append(action)
                return self._inject_rules(action, page_type, url)

        return "点击浏览器后退按钮，返回上一个页面。"


class BoundaryStrategy(ExplorationStrategy):
    """Boundary: test abnormal inputs on forms."""

    def __init__(self, rule_engine=None):
        super().__init__(rule_engine=rule_engine)

    def decide(self, page_info, visited_urls, visited_texts, step, url="", requirements=None):
        page_type = page_info.get("page_type", "unknown")

        if "login" in page_type:
            return "在用户名输入框填入'admin'，密码输入框填入'admin'，然后点击登录按钮。"

        boundary_values = [
            "清空所有必填字段后直接点击提交按钮",
            "在所有输入框中输入<script>alert(1)</script>然后点击提交",
            "在数字字段输入-1，在文本字段输入1000个字符后点击提交",
            "不填写任何字段直接点击提交按钮",
        ]
        instruction = f"对当前页面执行边界测试：{boundary_values[step % len(boundary_values)]}。"

        if self._rule_engine:
            ctx = self._rule_engine.build_context_for_strategy(page_type, url)
            if ctx:
                instruction = f"{ctx}\n\n推荐操作：{instruction}"

        return instruction
