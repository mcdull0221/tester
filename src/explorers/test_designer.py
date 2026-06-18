"""Real-time test case designer - designs cases during exploration."""
from __future__ import annotations
from loguru import logger


class TestDesigner:
    """Design test cases in real-time based on page exploration."""

    def __init__(self, llm_api_key: str = ""):
        self._api_key = llm_api_key
        self._results: dict[str, list[dict]] = {}

    def design_cases_from_snapshot(self, snapshot: dict, requirement: dict = None) -> list[dict]:
        """Design test cases from VL snapshot, optionally guided by requirements.

        Args:
            snapshot: VL analysis result with elements, suggested_actions, etc.
            requirement: Optional parsed requirement with content and functional_points
        """
        cases = []
        elements = snapshot.get("elements", [])
        suggested = snapshot.get("suggested_actions", [])
        page_summary = snapshot.get("page_summary", "")

        # Extract actual input placeholders and button texts from elements
        input_placeholders = [e.get("text", "") for e in elements if e.get("type") == "input" and e.get("text")]
        button_texts = [e.get("text", "") for e in elements if e.get("type") == "button" and e.get("text")]

        # Build requirement context for test design
        req_context = ""
        if requirement:
            req_context = requirement.get("content", "")
            points = requirement.get("functional_points", [])
            if points:
                req_context += "\n\n需求功能点:\n" + "\n".join(f"- {p}" for p in points)

        for action in suggested:
            action_type = action.get("action", "")
            target = action.get("target", "")
            reason = action.get("reason", "")

            if action_type == "click":
                # Enrich with requirement context
                test_point = reason or f"验证{target}按钮功能"
                if req_context:
                    test_point += f" (基于需求: {req_context[:100]})"

                cases.append({
                    "name": f"点击{target}功能验证",
                    "priority": "P0",
                    "category": "functional",
                    "steps": [{"action": "click", "target": target, "expected": "操作成功执行"}],
                    "test_point": test_point,
                    "requirement_ref": req_context[:200] if req_context else "",
                })
            elif action_type == "fill":
                value = action.get("value", "test")
                req_ref = req_context[:200] if req_context else ""
                cases.append({
                    "name": f"{target}输入框测试",
                    "priority": "P1",
                    "category": "functional",
                    "steps": [{"action": "fill", "target": target, "value": value, "expected": "输入成功"}],
                    "test_point": f"验证{target}输入框功能",
                    "requirement_ref": req_ref,
                })
                cases.append({
                    "name": f"{target}输入框边界测试",
                    "priority": "P2",
                    "category": "boundary",
                    "steps": [{"action": "fill", "target": target, "value": "<script>alert(1)</script>", "expected": "XSS安全"}],
                    "test_point": f"验证{target}输入框XSS防护",
                    "requirement_ref": req_ref,
                })

        # Requirement-specific test cases
        if requirement:
            functional_points = requirement.get("functional_points", [])
            for fp in functional_points:
                # Try to match requirement point to page elements
                matched_elements = [e for e in elements if fp[:5] in str(e)]
                if matched_elements:
                    cases.append({
                        "name": f"需求验证: {fp[:30]}",
                        "priority": "P0",
                        "category": "requirement",
                        "steps": [{"action": "assert", "target": fp[:30], "expected": "需求功能点在页面上可访问"}],
                        "test_point": f"验证需求: {fp}",
                        "requirement_ref": fp,
                    })

        # Dynamic list page test
        page_type = snapshot.get("page_type", "")
        if page_type == "list" and input_placeholders and button_texts:
            first_input = input_placeholders[0]
            search_btn = None
            for bt in button_texts:
                if any(kw in bt for kw in ["搜索", "查询", "搜 索"]):
                    search_btn = bt
                    break
            if not search_btn and button_texts:
                search_btn = button_texts[0]

            if first_input and search_btn:
                cases.append({
                    "name": f"列表页搜索功能",
                    "priority": "P0",
                    "category": "functional",
                    "steps": [
                        {"action": "fill", "target": first_input, "value": "test", "expected": "输入成功"},
                        {"action": "click", "target": search_btn, "expected": "搜索执行，结果更新"},
                    ],
                    "test_point": f"验证列表页搜索功能（输入框: {first_input}, 按钮: {search_btn}）",
                })

        return cases

    def record_exploration_result(self, page_url: str, action: str, target: str, success: bool):
        if page_url not in self._results:
            self._results[page_url] = []
        self._results[page_url].append({
            "action": action, "target": target, "success": success,
        })

    def get_results_for_page(self, page_url: str) -> list[dict]:
        return self._results.get(page_url, [])
