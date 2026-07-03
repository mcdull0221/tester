import pytest
from src.core.explorer.vl_quota_manager import VLQuotaManager
from src.core.explorer.heuristic_rules import DecisionContext

def test_should_use_vl_within_quota():
    qm = VLQuotaManager(base_quota=30)
    context = DecisionContext(key_elements=[{"type": "button"}] * 20)
    assert qm.should_use_vl(context) is True

def test_should_use_vl_exceed_quota():
    qm = VLQuotaManager(base_quota=30)
    for _ in range(30):
        qm.record_usage()
    context = DecisionContext()
    assert qm.should_use_vl(context) is False

def test_should_use_vl_simple_page():
    qm = VLQuotaManager(base_quota=30)
    for _ in range(20):
        qm.record_usage()
    context = DecisionContext(key_elements=[{"type": "button"}] * 5)  # 简单页面
    assert qm.should_use_vl(context) is False  # 简单页面在配额过半时不调用
