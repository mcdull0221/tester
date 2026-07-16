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

        # Strategy-specific case generation (支持多种页面类型格式)
        if page_type in ("list_page", "list"):
            cases.extend(self._generate_list_page_cases(page_url, page_type, elements))
        elif page_type in ("form_page", "form"):
            cases.extend(self._generate_form_page_cases(page_url, page_type, elements))
        elif page_type in ("detail_page", "detail"):
            cases.extend(self._generate_detail_page_cases(page_url, page_type, elements))
        elif page_type in ("home_page", "home", "dashboard"):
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
        
        # Case 1: 每个按钮都生成用例
        for btn in buttons:
            btn_text = btn.get("text", "按钮")
            if btn_text in ["创建", "新增", "添加"]:
                cases.append({
                    "name": f"列表页-创建{btn_text}",
                    "priority": "P0",
                    "page_url": url,
                    "steps": [
                        {"action": "tap", "target": btn_text, "description": f"点击{btn_text}按钮"},
                        {"action": "assert", "target": "form_visible", "description": f"验证{btn_text}表单显示"},
                    ],
                })
            elif btn_text in ["编辑", "修改"]:
                cases.append({
                    "name": f"列表页-{btn_text}记录",
                    "priority": "P1",
                    "page_url": url,
                    "steps": [
                        {"action": "tap", "target": btn_text, "description": f"点击{btn_text}按钮"},
                        {"action": "assert", "target": "form_visible", "description": f"验证{btn_text}表单显示"},
                    ],
                })
            elif btn_text in ["删除", "移除"]:
                cases.append({
                    "name": f"列表页-{btn_text}记录",
                    "priority": "P1",
                    "page_url": url,
                    "steps": [
                        {"action": "tap", "target": btn_text, "description": f"点击{btn_text}按钮"},
                        {"action": "assert", "target": "confirm_dialog", "description": f"验证{btn_text}确认对话框显示"},
                    ],
                })
            elif btn_text in ["搜索", "查询"]:
                cases.append({
                    "name": "列表页-搜索筛选",
                    "priority": "P1",
                    "page_url": url,
                    "steps": [
                        {"action": "input", "target": "搜索框", "value": "测试", "description": "输入搜索关键词"},
                        {"action": "tap", "target": btn_text, "description": f"点击{btn_text}按钮"},
                        {"action": "assert", "target": "results_updated", "description": "验证列表数据刷新"},
                    ],
                })
            elif btn_text in ["导出", "下载"]:
                cases.append({
                    "name": f"列表页-{btn_text}数据",
                    "priority": "P2",
                    "page_url": url,
                    "steps": [
                        {"action": "tap", "target": btn_text, "description": f"点击{btn_text}按钮"},
                        {"action": "assert", "target": "download_started", "description": f"验证{btn_text}操作开始"},
                    ],
                })
        
        # Case 2: 输入框搜索
        if inputs:
            cases.append({
                "name": "列表页-输入框筛选",
                "priority": "P2",
                "page_url": url,
                "steps": [
                    {"action": "input", "target": inputs[0].get("text", ""), "value": "测试", "description": f"在{inputs[0].get('text', '')}中输入内容"},
                    {"action": "assert", "target": "input_accepted", "description": "验证输入被接受"},
                ],
            })
        
        return cases

    def _generate_form_page_cases(self, url: str, page_type: str, elements: list[dict]) -> list[dict]:
        cases = []
        inputs = [e for e in elements if e.get("type") in ("input", "textarea")]
        buttons = [e for e in elements if e.get("type") == "button"]
        submit = [b for b in buttons if any(k in b.get("text", "") for k in ("提交", "保存", "确定", "创建"))]
        cancel = [b for b in buttons if any(k in b.get("text", "") for k in ("取消", "返回", "关闭"))]
        
        # Case 1: 正常提交
        if inputs and submit:
            steps = []
            for inp in inputs[:5]:
                steps.append({"action": "input", "target": inp.get("text", ""), "value": "测试数据", "description": f"填写{inp.get('text', '')}"})
            steps.append({"action": "tap", "target": submit[0].get("text", ""), "description": "提交表单"})
            steps.append({"action": "assert", "target": "submit_success", "description": "验证提交成功提示"})
            cases.append({"name": "表单页-正常提交", "priority": "P0", "page_url": url, "steps": steps})
        
        # Case 2: 空值校验
        if submit:
            cases.append({
                "name": "表单页-空值校验",
                "priority": "P1",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": submit[0].get("text", ""), "description": "不填任何内容直接提交"},
                    {"action": "assert", "target": "validation_error", "description": "验证必填项校验提示出现"},
                ],
            })
        
        # Case 3: 取消操作
        if cancel:
            cases.append({
                "name": "表单页-取消操作",
                "priority": "P2",
                "page_url": url,
                "steps": [
                    {"action": "input", "target": "表单", "value": "测试数据", "description": "填写一些数据"},
                    {"action": "tap", "target": cancel[0].get("text", ""), "description": f"点击{cancel[0].get('text', '')}"},
                    {"action": "assert", "target": "form_closed", "description": "验证表单关闭"},
                ],
            })
        
        # Case 4: 每个输入框的边界值测试
        for inp in inputs[:3]:
            inp_name = inp.get("text", "输入框")
            cases.append({
                "name": f"表单页-{inp_name}边界值",
                "priority": "P2",
                "page_url": url,
                "steps": [
                    {"action": "input", "target": inp_name, "value": "", "description": f"清空{inp_name}"},
                    {"action": "tap", "target": submit[0].get("text", "") if submit else "提交", "description": "提交"},
                    {"action": "assert", "target": "validation_error", "description": f"验证{inp_name}校验"},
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
        
        # 查找所有可点击元素（不依赖 location 属性）
        clickable = [e for e in elements if e.get("type") in ("link", "button", "menu_item")]
        
        # 为每个可点击元素生成用例
        for elem in clickable:
            elem_text = elem.get("text", "未知")
            cases.append({
                "name": f"首页-点击{elem_text}",
                "priority": "P1",
                "page_url": url,
                "steps": [
                    {"action": "tap", "target": elem_text, "description": f"点击{elem_text}"},
                    {"action": "assert", "target": "page_changed", "description": f"验证跳转到{elem_text}页面"},
                ],
            })
        
        return cases

    def _generate_generic_cases(self, url: str, page_type: str, elements: list[dict]) -> list[dict]:
        clickable = [e for e in elements if e.get("type") in ("button", "link", "element", "menu_item", "nav_menu")]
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
        # 即使没有可点击元素，也生成一个页面加载验证用例
        if elements:
            return [{
                "name": f"页面-验证{page_type}页面加载",
                "priority": "P2",
                "page_url": url,
                "steps": [
                    {"action": "navigate", "target": url, "description": "访问页面"},
                    {"action": "assert", "target": "page_loaded", "description": "验证页面正常加载"},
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
