"""Real-time test case designer - designs cases during exploration."""
from __future__ import annotations
from loguru import logger


class TestDesigner:
    """Design test cases in real-time based on page exploration."""

    def __init__(self, llm_api_key: str = ""):
        self._api_key = llm_api_key
        self._results: dict[str, list[dict]] = {}

    def design_cases_from_snapshot(self, snapshot: dict) -> list[dict]:
        cases = []
        elements = snapshot.get("elements", [])
        suggested = snapshot.get("suggested_actions", [])

        for action in suggested:
            action_type = action.get("action", "")
            target = action.get("target", "")
            reason = action.get("reason", "")

            if action_type == "click":
                cases.append({
                    "name": f"点击{target}功能验证",
                    "priority": "P0",
                    "category": "functional",
                    "steps": [{"action": "click", "target": target, "expected": "操作成功执行"}],
                    "test_point": reason or f"验证{target}按钮功能",
                })
            elif action_type == "fill":
                value = action.get("value", "test")
                cases.append({
                    "name": f"{target}输入框测试",
                    "priority": "P1",
                    "category": "functional",
                    "steps": [{"action": "fill", "target": target, "value": value, "expected": "输入成功"}],
                    "test_point": f"验证{target}输入框功能",
                })
                cases.append({
                    "name": f"{target}输入框边界测试",
                    "priority": "P2",
                    "category": "boundary",
                    "steps": [{"action": "fill", "target": target, "value": "<script>alert(1)</script>", "expected": "XSS安全"}],
                    "test_point": f"验证{target}输入框XSS防护",
                })

        page_type = snapshot.get("page_type", "")
        if page_type == "list":
            cases.append({
                "name": "列表页搜索功能",
                "priority": "P0",
                "category": "functional",
                "steps": [
                    {"action": "fill", "target": "搜索框", "value": "test", "expected": "搜索执行"},
                    {"action": "click", "target": "搜索按钮", "expected": "结果更新"},
                ],
                "test_point": "验证列表页搜索功能",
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
