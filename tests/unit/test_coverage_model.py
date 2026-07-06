"""CoverageModel 单元测试"""
import pytest
import time
from src.core.explorer.coverage_model import CoverageModel, ExitCriteria, CoverageDimension


def test_start_coverage():
    """测试开始覆盖度追踪"""
    model = CoverageModel()
    model.start(
        total_features=10,
        total_paths=20,
        critical_features=2,
        high_risk_features=5
    )
    
    summary = model.get_metrics_summary()
    assert summary["features_explored"] == "0/10"
    assert summary["critical_explored"] == "0/2"


def test_record_feature_explored():
    """测试记录功能已探索"""
    model = CoverageModel()
    model.start(total_features=10, total_paths=20, critical_features=2, high_risk_features=5)
    
    model.record_feature_explored("创建订单")
    model.record_feature_explored("删除订单")
    
    coverage = model.get_coverage(CoverageDimension.FUNCTIONAL)
    assert coverage == 0.2  # 2/10


def test_record_path_explored():
    """测试记录路径已探索"""
    model = CoverageModel()
    model.start(total_features=10, total_paths=20, critical_features=2, high_risk_features=5)
    
    model.record_path_explored("path_001")
    model.record_path_explored("path_002")
    model.record_path_explored("path_003")
    
    coverage = model.get_coverage(CoverageDimension.PATH)
    assert coverage == 0.15  # 3/20


def test_risk_coverage():
    """测试风险覆盖度"""
    model = CoverageModel()
    model.start(total_features=10, total_paths=20, critical_features=2, high_risk_features=5)
    
    model.record_critical_explored(1)
    model.record_high_risk_explored(3)
    
    coverage = model.get_coverage(CoverageDimension.RISK)
    # (1+3) / (2+5) = 4/7 ≈ 0.57
    assert 0.5 < coverage < 0.7


def test_should_stop_by_functional_coverage():
    """测试按功能覆盖度停止"""
    criteria = ExitCriteria(min_functional_coverage=0.5)
    model = CoverageModel(criteria)
    model.start(total_features=10, total_paths=20, critical_features=2, high_risk_features=5)
    
    # 探索 6 个功能 (60%)
    for i in range(6):
        model.record_feature_explored(f"feature_{i}")
    
    result = model.should_stop()
    assert result["should_stop"] is True
    assert any("功能覆盖度" in r for r in result["reasons"])


def test_should_not_stop():
    """测试未达到停止条件"""
    criteria = ExitCriteria(min_functional_coverage=0.8, max_duration_sec=3600)
    model = CoverageModel(criteria)
    model.start(total_features=10, total_paths=20, critical_features=2, high_risk_features=5)
    
    model.record_feature_explored("feature_1")
    
    result = model.should_stop()
    assert result["should_stop"] is False


def test_overall_coverage():
    """测试综合覆盖度"""
    model = CoverageModel()
    model.start(total_features=10, total_paths=20, critical_features=2, high_risk_features=5)
    
    model.record_feature_explored("feature_1")
    model.record_critical_explored(1)
    model.record_high_risk_explored(2)
    
    coverage = model.get_coverage()
    # 功能覆盖 0.1 * 0.4 + 风险覆盖 (1+2)/(2+5) * 0.6
    assert 0.2 < coverage < 0.5
