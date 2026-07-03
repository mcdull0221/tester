import pytest
from src.core.explorer.adaptive_learner import AdaptiveLearner
from src.core.explorer.action_feedback import ActionFeedback

def test_record_action_result():
    al = AdaptiveLearner()
    feedback = ActionFeedback("act_001", "点击按钮A", True, None, "https://example.com/page1", "https://example.com/page2", 1000, 1.0)
    al.record_action_result(feedback)
    rate = al.get_element_success_rate("https://example.com/page1", "点击按钮A")
    assert rate == 1.0

def test_get_element_success_rate():
    al = AdaptiveLearner()
    # 成功 2 次，失败 1 次
    al.record_action_result(ActionFeedback("act_001", "按钮A", True, None, "url1", "url2", 1000, 1.0))
    al.record_action_result(ActionFeedback("act_002", "按钮A", True, None, "url1", "url2", 1000, 2.0))
    al.record_action_result(ActionFeedback("act_003", "按钮A", False, "element_not_found", "url1", None, 500, 3.0))
    rate = al.get_element_success_rate("url1", "按钮A")
    assert rate == 2/3

def test_get_recommendations():
    al = AdaptiveLearner()
    # 按钮A 成功率 100%，按钮B 成功率 50%
    al.record_action_result(ActionFeedback("act_001", "按钮A", True, None, "url1", "url2", 1000, 1.0))
    al.record_action_result(ActionFeedback("act_002", "按钮B", True, None, "url1", "url2", 1000, 2.0))
    al.record_action_result(ActionFeedback("act_003", "按钮B", False, None, "url1", None, 500, 3.0))
    
    context = type('Context', (), {'current_url': 'url1', 'unclicked_buttons': [type('Button', (), {'text': '按钮A'})(), type('Button', (), {'text': '按钮B'})()]})()
    recommendations = al.get_recommendations(context)
    assert recommendations[0] == "按钮A"  # 高成功率优先
