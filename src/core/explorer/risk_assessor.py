"""风险评估器 - 为功能排序风险优先级"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from enum import Enum


class RiskLevel(Enum):
    """风险等级"""
    CRITICAL = "critical"  # 极高风险
    HIGH = "high"          # 高风险
    MEDIUM = "medium"      # 中等风险
    LOW = "low"            # 低风险


@dataclass
class RiskDimension:
    """风险维度"""
    usage_frequency: float = 0.5      # 使用频率 (0-1)
    business_importance: float = 0.5  # 业务重要性 (0-1)
    data_risk: float = 0.0           # 数据风险 (0-1)，涉及钱/隐私/不可逆
    complexity: float = 0.5          # 复杂度 (0-1)
    historical_defects: float = 0.0  # 历史缺陷密度 (0-1)


@dataclass
class Feature:
    """功能"""
    name: str
    url: str
    feature_type: str  # button/link/menu/form/list
    risk_score: float = 0.0
    risk_level: RiskLevel = RiskLevel.LOW
    risk_dimensions: RiskDimension = field(default_factory=RiskDimension)


class RiskAssessor:
    """风险评估器 - 为功能排序风险优先级"""
    
    # 风险维度权重
    WEIGHTS = {
        "usage_frequency": 0.2,
        "business_importance": 0.3,
        "data_risk": 0.25,
        "complexity": 0.15,
        "historical_defects": 0.1,
    }
    
    # 风险等级阈值
    THRESHOLDS = {
        RiskLevel.CRITICAL: 0.8,
        RiskLevel.HIGH: 0.6,
        RiskLevel.MEDIUM: 0.4,
        RiskLevel.LOW: 0.0,
    }
    
    def __init__(self):
        self._features: List[Feature] = []
        self._risk_history: Dict[str, List[float]] = {}
    
    def assess(self, features: List[Dict[str, Any]], 
               page_context: Dict[str, Any] = None) -> List[Feature]:
        """评估功能风险
        
        Args:
            features: 功能列表，每个功能包含 name, url, type 等
            page_context: 页面上下文信息
        Returns:
            按风险排序的功能列表
        """
        assessed_features = []
        
        for feature_dict in features:
            feature = Feature(
                name=feature_dict.get("name", ""),
                url=feature_dict.get("url", ""),
                feature_type=feature_dict.get("type", "unknown"),
            )
            
            # 评估各风险维度
            dimensions = self._assess_dimensions(feature, page_context)
            feature.risk_dimensions = dimensions
            
            # 计算综合风险分数
            feature.risk_score = self._calculate_risk_score(dimensions)
            
            # 确定风险等级
            feature.risk_level = self._determine_risk_level(feature.risk_score)
            
            assessed_features.append(feature)
        
        # 按风险分数排序（高风险在前）
        assessed_features.sort(key=lambda f: f.risk_score, reverse=True)
        
        self._features = assessed_features
        return assessed_features
    
    def _assess_dimensions(self, feature: Feature, 
                          page_context: Dict[str, Any] = None) -> RiskDimension:
        """评估各风险维度"""
        dimensions = RiskDimension()
        
        # 1. 使用频率（基于功能类型推断）
        if feature.feature_type in ["button", "link"]:
            dimensions.usage_frequency = 0.7  # 按钮/链接通常使用频繁
        elif feature.feature_type == "menu_item":
            dimensions.usage_frequency = 0.8  # 菜单项使用更频繁
        elif feature.feature_type == "form":
            dimensions.usage_frequency = 0.5  # 表单中等频率
        
        # 2. 业务重要性（基于功能名称推断）
        high_importance_keywords = ["创建", "删除", "提交", "支付", "订单", "用户"]
        if any(kw in feature.name for kw in high_importance_keywords):
            dimensions.business_importance = 0.8
        
        # 3. 数据风险（基于功能名称推断）
        high_risk_keywords = ["删除", "支付", "退款", "修改密码", "删除账户"]
        if any(kw in feature.name for kw in high_risk_keywords):
            dimensions.data_risk = 0.9
        elif any(kw in feature.name for kw in ["编辑", "修改", "更新"]):
            dimensions.data_risk = 0.5
        
        # 4. 复杂度（基于功能类型推断）
        if feature.feature_type == "form":
            dimensions.complexity = 0.7  # 表单较复杂
        elif feature.feature_type == "list":
            dimensions.complexity = 0.5  # 列表中等
        
        # 5. 历史缺陷密度（如果有历史数据）
        if feature.url in self._risk_history:
            history = self._risk_history[feature.url]
            dimensions.historical_defects = sum(history) / len(history) if history else 0
        
        return dimensions
    
    def _calculate_risk_score(self, dimensions: RiskDimension) -> float:
        """计算综合风险分数"""
        score = (
            dimensions.usage_frequency * self.WEIGHTS["usage_frequency"] +
            dimensions.business_importance * self.WEIGHTS["business_importance"] +
            dimensions.data_risk * self.WEIGHTS["data_risk"] +
            dimensions.complexity * self.WEIGHTS["complexity"] +
            dimensions.historical_defects * self.WEIGHTS["historical_defects"]
        )
        return min(score, 1.0)  # 限制在 0-1 范围
    
    def _determine_risk_level(self, score: float) -> RiskLevel:
        """确定风险等级"""
        if score >= self.THRESHOLDS[RiskLevel.CRITICAL]:
            return RiskLevel.CRITICAL
        elif score >= self.THRESHOLDS[RiskLevel.HIGH]:
            return RiskLevel.HIGH
        elif score >= self.THRESHOLDS[RiskLevel.MEDIUM]:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW
    
    def update_defect_history(self, url: str, has_defect: bool):
        """更新缺陷历史"""
        if url not in self._risk_history:
            self._risk_history[url] = []
        self._risk_history[url].append(1.0 if has_defect else 0.0)
        # 只保留最近 10 次
        self._risk_history[url] = self._risk_history[url][-10:]
    
    def get_risk_summary(self) -> Dict[str, Any]:
        """获取风险评估摘要"""
        if not self._features:
            return {"total_features": 0}
        
        return {
            "total_features": len(self._features),
            "critical_count": sum(1 for f in self._features if f.risk_level == RiskLevel.CRITICAL),
            "high_count": sum(1 for f in self._features if f.risk_level == RiskLevel.HIGH),
            "medium_count": sum(1 for f in self._features if f.risk_level == RiskLevel.MEDIUM),
            "low_count": sum(1 for f in self._features if f.risk_level == RiskLevel.LOW),
            "avg_risk_score": sum(f.risk_score for f in self._features) / len(self._features),
        }
