"""Test case designer — generates cases from VL analysis during exploration."""
from __future__ import annotations
import json


class TestCaseDesigner:
    """Generate test cases from page analysis, called after each VL analysis step."""

    def generate_from_elements(self, page_url: str, page_type: str,
                               page_summary: str, elements: list[dict],
                               strategy: str = "broad") -> list[dict]:
        """Generate test cases from a page's interactive elements.

        Args:
            page_url: Current page URL
            page_type: list_page / form_page / detail_page / etc
            page_summary: VL's one-line description
            elements: interactive_elements from VL analysis
            strategy: Exploration strategy (broad/deep/boundary)
        Returns:
            List of test case dicts with name, priority, steps, etc.
        """
        if not elements:
            return []

        cases = []

        # Strategy-specific case generation
        if page_type == "list_page":
            cases.extend(self._generate_list_page_cases(page_url, page_type, elements))
        elif page_type == "form_page":
            cases.extend(self._generate_form_page_cases(page_url, page_type, elements))
        elif page_type == "detail_page":
            cases.extend(self._generate_detail_page_cases(page_url, page_type, elements))
        elif page_type == "home_page" or page_type == "dashboard":
            cases.extend(self._generate_dashboard_cases(page_url, page_type, elements))
        else:
            cases.extend(self._generate_generic_cases(page_url, page_type, elements))

        # Add navigation test case if there are navigation elements
        nav_elements = [e for e in elements if e.get("type") == "link" and e.get("location") in ("sidebar-left", "top-center", "top-left")]
        if len(nav_elements) >= 2:
            cases.append(self._make_navigation_case(page_url, nav_elements[:5]))

        return cases

    def _generate_list_page_cases(self, url: str, page_type: str, elements: list[dict]) -> list[dict]:
        cases = []
        buttons = [e for e in elements if e.get("type") == "button"]
        inputs = [e for e in elements if e.get("type") == "input"]
        dropdowns = [e for e in elements if e.get("type") == "dropdown"]
        links = [e for e in elements if e.get("type") in ("link", "button") and "查看" in e.get("text", "")]
        pagination = [e for e in elements if e.get("type") == "pagination"]

        # Case 1: View detail from list
        if links:
            el = links[0]
            cases.append({
                "name": f"列表页-查看{el.get('text', '详情')}",
                "priority": "P0",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": el.get("text", ""), "description": f"点击{el.get('text', '')}进入详情"},
                    {"action": "assert", "target": "page_changed", "description": "验证页面跳转到详情页"},
                ],
            })

        # Case 2: Search/filter
        if inputs and buttons:
            search_btn = [b for b in buttons if "搜索" in b.get("text", "")]
            if search_btn:
                cases.append({
                    "name": "列表页-搜索筛选",
                    "priority": "P1",
                    "page_url": url,
                    "steps": [
                        {"action": "input", "target": inputs[0].get("text", ""), "value": "测试", "description": "输入搜索关键词"},
                        {"action": "tap", "target": search_btn[0].get("text", ""), "description": "点击搜索按钮"},
                        {"action": "assert", "target": "results_updated", "description": "验证列表数据刷新"},
                    ],
                })

        # Case 3: Reset filters
        reset_btn = [b for b in buttons if "重置" in b.get("text", "")]
        if reset_btn and inputs:
            cases.append({
                "name": "列表页-重置筛选",
                "priority": "P2",
                "page_url": url,
                "steps": [
                    {"action": "input", "target": inputs[0].get("text", ""), "value": "测试", "description": "输入筛选条件"},
                    {"action": "tap", "target": reset_btn[0].get("text", ""), "description": "点击重置"},
                    {"action": "assert", "target": "filters_cleared", "description": "验证筛选条件已清空"},
                ],
            })

        # Case 4: Pagination
        if pagination:
            next_pages = [p for p in pagination if p.get("text", "").isdigit() and p.get("text") != "1"]
            if next_pages:
                cases.append({
                    "name": "列表页-翻页",
                    "priority": "P2",
                    "page_url": url,
                    "steps": [
                        {"action": "tap", "target": next_pages[0].get("text", ""), "description": f"点击第{next_pages[0].get('text', '')}页"},
                        {"action": "assert", "target": "page_changed", "description": "验证列表数据切换到第2页"},
                    ],
                })

        # Case 5: Dropdown filter
        if dropdowns:
            cases.append({
                "name": f"列表页-筛选{dropdowns[0].get('text', '')}",
                "priority": "P2",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": dropdowns[0].get("text", ""), "description": f"展开{dropdowns[0].get('text', '')}下拉框"},
                    {"action": "assert", "target": "dropdown_visible", "description": "验证下拉选项列表显示"},
                ],
            })

        return cases

    def _generate_form_page_cases(self, url: str, page_type: str, elements: list[dict]) -> list[dict]:
        cases = []
        inputs = [e for e in elements if e.get("type") in ("input", "textarea")]
        submit = [e for e in elements if e.get("type") == "button" and any(k in e.get("text", "") for k in ("提交", "保存", "确定", "创建"))]

        if inputs and submit:
            # Case 1: Submit with valid data
            steps = []
            for inp in inputs[:5]:
                steps.append({"action": "input", "target": inp.get("text", ""), "value": "测试数据", "description": f"填写{inp.get('text', '')}"})
            steps.append({"action": "tap", "target": submit[0].get("text", ""), "description": "提交表单"})
            steps.append({"action": "assert", "target": "submit_success", "description": "验证提交成功提示"})
            cases.append({"name": "表单页-正常提交", "priority": "P0", "page_url": url, "steps": steps})

            # Case 2: Submit with empty required fields
            cases.append({
                "name": "表单页-空值校验",
                "priority": "P1",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": submit[0].get("text", ""), "description": "不填任何内容直接提交"},
                    {"action": "assert", "target": "validation_error", "description": "验证必填项校验提示出现"},
                ],
            })

        return cases

    def _generate_detail_page_cases(self, url: str, page_type: str, elements: list[dict]) -> list[dict]:
        cases = []
        back = [e for e in elements if "返回" in e.get("text", "") or "back" in e.get("text", "").lower()]
        edit = [e for e in elements if "编辑" in e.get("text", "") or "修改" in e.get("text", "")]
        delete = [e for e in elements if "删除" in e.get("text", "")]

        if back:
            cases.append({
                "name": "详情页-返回列表",
                "priority": "P1",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": back[0].get("text", ""), "description": "点击返回按钮"},
                    {"action": "assert", "target": "page_changed", "description": "验证返回到列表页"},
                ],
            })

        return cases

    def _generate_dashboard_cases(self, url: str, page_type: str, elements: list[dict]) -> list[dict]:
        cases = []
        cards = [e for e in elements if e.get("type") in ("link", "button") and e.get("location") in ("center-left", "center", "center-right")]
        if cards:
            cases.append({
                "name": "首页-功能入口导航",
                "priority": "P0",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": cards[0].get("text", ""), "description": f"点击{cards[0].get('text', '')}入口"},
                    {"action": "assert", "target": "page_changed", "description": "验证跳转到目标页面"},
                ],
            })
        return cases

    def _generate_generic_cases(self, url: str, page_type: str, elements: list[dict]) -> list[dict]:
        clickable = [e for e in elements if e.get("type") in ("button", "link")]
        if clickable:
            return [{
                "name": f"页面-点击{clickable[0].get('text', '主要按钮')}",
                "priority": "P2",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": clickable[0].get("text", ""), "description": f"点击{clickable[0].get('text', '')}"},
                    {"action": "assert", "target": "no_error", "description": "验证无JS报错"},
                ],
            }]
        return []

    def _make_navigation_case(self, url: str, nav_elements: list[dict]) -> dict:
        return {
            "name": "页面-侧边栏导航切换",
            "priority": "P1",
            "page_url": url,
            "steps": [
                {"action": "tap", "target": nav_elements[0].get("text", ""), "description": f"点击{nav_elements[0].get('text', '')}"},
                {"action": "assert", "target": "page_changed", "description": "验证页面切换"},
                {"action": "tap", "target": "返回", "description": "返回原页面"},
            ],
        }
