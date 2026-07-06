"""RiskAssessor 单元测试"""
import pytest
from src.core.explorer.risk_assessor import RiskAssessor, RiskLevel, Feature


def test_assess_basic_features():
    """测试基本功能风险评估"""
    assessor = RiskAssessor()
    features = [
        {"name": "创建订单", "url": "/order/create", "type": "button"},
        {"name": "删除订单", "url": "/order/delete", "type": "button"},
        {"name": "查看列表", "url": "/order/list", "type": "link"},
    ]
    
    result = assessor.assess(features)
    
    assert len(result) == 3
    assert all(isinstance(f, Feature) for f in result)
    # 删除订单应该风险最高
    assert result[0].name == "删除订单"


def test_risk_level_classification():
    """测试风险等级分类"""
    assessor = RiskAssessor()
    features = [
        {"name": "删除账户", "url": "/account/delete", "type": "button"},
        {"name": "修改密码", "url": "/account/password", "type": "button"},
        {"name": "查看帮助", "url": "/help", "type": "link"},
    ]
    
    result = assessor.assess(features)
    
    # 删除账户应该是高风险
    delete_feature = next(f for f in result if f.name == "删除账户")
    assert delete_feature.risk_level in [RiskLevel.CRITICAL, RiskLevel.HIGH]
    
    # 查看帮助应该是低风险
    help_feature = next(f for f in result if f.name == "查看帮助")
    assert help_feature.risk_level in [RiskLevel.LOW, RiskLevel.MEDIUM]


def test_risk_dimensions():
    """测试风险维度评估"""
    assessor = RiskAssessor()
    features = [
        {"name": "支付订单", "url": "/order/pay", "type": "button"},
    ]
    
    result = assessor.assess(features)
    
    pay_feature = result[0]
    # 支付应该有高数据风险
    assert pay_feature.risk_dimensions.data_risk > 0.5
    # 支付应该有高业务重要性
    assert pay_feature.risk_dimensions.business_importance > 0.5


def test_defect_history_update():
    """测试缺陷历史更新"""
    assessor = RiskAssessor()
    
    # 更新缺陷历史
    assessor.update_defect_history("/order/list", True)
    assessor.update_defect_history("/order/list", False)
    assessor.update_defect_history("/order/list", True)
    
    # 评估功能
    features = [
        {"name": "订单列表", "url": "/order/list", "type": "list"},
    ]
    result = assessor.assess(features)
    
    # 应该有历史缺陷密度
    list_feature = result[0]
    assert list_feature.risk_dimensions.historical_defects > 0


def test_get_risk_summary():
    """测试获取风险摘要"""
    assessor = RiskAssessor()
    features = [
        {"name": "删除订单", "url": "/order/delete", "type": "button"},
        {"name": "查看帮助", "url": "/help", "type": "link"},
    ]
    
    assessor.assess(features)
    summary = assessor.get_risk_summary()
    
    assert summary["total_features"] == 2
    assert "critical_count" in summary
    assert "high_count" in summary
    assert "avg_risk_score" in summary


def test_features_sorted_by_risk():
    """测试功能按风险排序"""
    assessor = RiskAssessor()
    features = [
        {"name": "查看帮助", "url": "/help", "type": "link"},
        {"name": "删除订单", "url": "/order/delete", "type": "button"},
        {"name": "创建订单", "url": "/order/create", "type": "button"},
    ]
    
    result = assessor.assess(features)
    
    # 应该按风险降序排列
    risk_scores = [f.risk_score for f in result]
    assert risk_scores == sorted(risk_scores, reverse=True)
