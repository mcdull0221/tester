import pytest
from src.core.explorer.heuristic_rules import HeuristicRules, DecisionContext

def test_rule_r1_continue_flow():
    hr = HeuristicRules()
    context = DecisionContext(
        current_flow_id="flow_001",
        key_elements=[{"type": "button", "text": "下一步"}]
    )
    decision = hr.apply(context)
    assert decision == "点击「下一步」按钮"

def test_rule_r3_unexplored_module():
    hr = HeuristicRules()
    context = DecisionContext(
        current_flow_id=None,
        unexplored_modules=["订单管理"]
    )
    decision = hr.apply(context)
    assert "订单管理" in decision

def test_rule_r4_unclicked_button():
    hr = HeuristicRules()
    context = DecisionContext(
        current_flow_id=None,
        unexplored_modules=[],
        unclicked_buttons=["按钮A", "按钮B"]
    )
    decision = hr.apply(context)
    assert "按钮A" in decision

def test_rule_r5_return_back():
    hr = HeuristicRules()
    context = DecisionContext(
        current_flow_id=None,
        unexplored_modules=[],
        unclicked_buttons=[],
        has_back_button=True
    )
    decision = hr.apply(context)
    assert "后退" in decision
