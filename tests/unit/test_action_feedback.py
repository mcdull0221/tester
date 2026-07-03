import pytest
import time
from src.core.explorer.action_feedback import ActionFeedback

def test_create_feedback():
    feedback = ActionFeedback(
        action_id="act_001",
        instruction="点击按钮A",
        success=True,
        error_type=None,
        page_url="https://example.com/page1",
        result_url="https://example.com/page2",
        duration_ms=1500,
        timestamp=time.time()
    )
    assert feedback.action_id == "act_001"
    assert feedback.success is True

def test_create_feedback_with_error():
    feedback = ActionFeedback(
        action_id="act_002",
        instruction="点击按钮B",
        success=False,
        error_type="element_not_found",
        page_url="https://example.com/page1",
        result_url=None,
        duration_ms=500,
        timestamp=time.time()
    )
    assert feedback.success is False
    assert feedback.error_type == "element_not_found"
