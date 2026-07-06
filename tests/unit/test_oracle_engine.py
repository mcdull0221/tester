"""OracleEngine 单元测试"""
import pytest
from src.core.explorer.oracle_engine import (
    OracleEngine, OracleType, OracleResult, ActionObservation
)


def test_common_sense_judge_success_with_change():
    """测试常识判断：操作成功且状态变化"""
    engine = OracleEngine()
    observation = ActionObservation(
        action="点击创建订单",
        before_state={"url": "/order/list"},
        after_state={"url": "/order/create"},
        success=True
    )
    
    results = engine.judge(observation)
    
    common_sense = next(r for r in results if r.oracle_type == OracleType.COMMON_SENSE)
    assert common_sense.passed is True


def test_common_sense_judge_success_without_change():
    """测试常识判断：操作成功但状态未变化"""
    engine = OracleEngine()
    observation = ActionObservation(
        action="点击编辑",
        before_state={"url": "/order/list"},
        after_state={"url": "/order/list"},  # 状态未变化
        success=True
    )
    
    results = engine.judge(observation)
    
    common_sense = next(r for r in results if r.oracle_type == OracleType.COMMON_SENSE)
    assert common_sense.passed is False


def test_industry_judge_order_submission():
    """测试行业惯例判断：下单后跳转"""
    engine = OracleEngine()
    observation = ActionObservation(
        action="提交订单",
        before_state={"url": "/order/create"},
        after_state={"url": "/order/detail/123"},
        success=True
    )
    
    results = engine.judge(observation)
    
    industry = next(r for r in results if r.oracle_type == OracleType.INDUSTRY_CONVENTION)
    assert industry.passed is True
    assert industry.confidence > 0.8


def test_internal_consistency_judge():
    """测试内部一致性判断：同类操作历史"""
    engine = OracleEngine()
    
    # 先执行几次成功操作
    for _ in range(5):
        engine.judge(ActionObservation(
            action="点击搜索",
            before_state={"url": "/search"},
            after_state={"url": "/search"},
            success=True
        ))
    
    # 再执行一次失败操作
    results = engine.judge(ActionObservation(
        action="点击搜索",
        before_state={"url": "/search"},
        after_state={"url": "/search"},
        success=False
    ))
    
    internal = next(r for r in results if r.oracle_type == OracleType.INTERNAL_CONSISTENCY)
    assert internal.passed is False


def test_self_consistency_judge():
    """测试自我一致性判断：相同操作结果稳定"""
    engine = OracleEngine()
    
    # 先执行一次成功操作
    engine.judge(ActionObservation(
        action="点击提交",
        before_state={"url": "/form"},
        after_state={"url": "/success"},
        success=True
    ))
    
    # 再执行一次失败操作
    results = engine.judge(ActionObservation(
        action="点击提交",
        before_state={"url": "/form"},
        after_state={"url": "/form"},  # 状态未变化
        success=False
    ))
    
    self_consistency = next(r for r in results if r.oracle_type == OracleType.SELF_CONSISTENCY)
    assert self_consistency.passed is False


def test_get_consensus_all_pass():
    """测试获取共识：全部通过"""
    engine = OracleEngine()
    results = [
        OracleResult(OracleType.COMMON_SENSE, True, 0.8, "test"),
        OracleResult(OracleType.INDUSTRY_CONVENTION, True, 0.9, "test"),
    ]
    
    consensus = engine.get_consensus(results)
    
    assert consensus["consensus"] == "all_pass"
    assert consensus["passed_count"] == 2


def test_get_consensus_majority_fail():
    """测试获取共识：多数失败"""
    engine = OracleEngine()
    results = [
        OracleResult(OracleType.COMMON_SENSE, False, 0.8, "test"),
        OracleResult(OracleType.INDUSTRY_CONVENTION, False, 0.9, "test"),
        OracleResult(OracleType.INTERNAL_CONSISTENCY, True, 0.7, "test"),
    ]
    
    consensus = engine.get_consensus(results)
    
    assert consensus["consensus"] == "majority_fail"
    assert consensus["passed_count"] == 1
