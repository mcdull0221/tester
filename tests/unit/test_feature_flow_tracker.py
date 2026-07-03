import pytest
from src.core.explorer.feature_flow_tracker import FeatureFlowTracker, FeatureFlow
from src.core.explorer.action_feedback import ActionFeedback

def test_start_flow():
    tracker = FeatureFlowTracker()
    flow_id = tracker.start_flow("创建订单", "https://example.com/order/list")
    assert flow_id is not None
    assert tracker.get_current_flow() is not None

def test_end_flow():
    tracker = FeatureFlowTracker()
    flow_id = tracker.start_flow("创建订单", "https://example.com/order/list")
    tracker.end_flow(flow_id, success=True)
    assert tracker.get_current_flow() is None
    assert len(tracker.completed_flows) == 1

def test_aggregate_flows():
    tracker = FeatureFlowTracker()
    history = [
        ActionFeedback("act_001", "点击创建订单", True, None, "https://example.com/order/list", "https://example.com/order/create", 1000, 1.0),
        ActionFeedback("act_002", "填写表单", True, None, "https://example.com/order/create", "https://example.com/order/create", 500, 2.0),
        ActionFeedback("act_003", "点击提交", True, None, "https://example.com/order/create", "https://example.com/order/list", 800, 3.0),
    ]
    flows = tracker.aggregate_flows(history)
    assert len(flows) == 1
    assert flows[0].trigger == "点击创建订单"
    assert flows[0].confidence == 1.0
