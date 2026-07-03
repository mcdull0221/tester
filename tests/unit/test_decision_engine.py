import pytest
from src.core.explorer.decision_engine import DecisionEngine
from src.core.explorer.heuristic_rules import DecisionContext

def test_decision_engine_heuristic_mode():
    de = DecisionEngine(vl_callback=None)
    context = DecisionContext(
        current_flow_id=None,
        unclicked_buttons=["按钮A"]
    )
    decision = de.decide(context)
    assert "按钮A" in decision

def test_decision_engine_needs_vl():
    de = DecisionEngine(vl_callback=lambda ctx: "VL建议：点击创建按钮")
    context = DecisionContext(
        current_flow_id=None,
        unclicked_buttons=[],
        consecutive_no_new=3
    )
    decision = de.decide(context)
    assert "VL建议" in decision
