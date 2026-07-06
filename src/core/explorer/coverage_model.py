"""覆盖度模型 - 评估探索覆盖度和退出标准"""
from dataclasses import dataclass, field
from typing import Dict, List, Set, Any
from enum import Enum
import time


class CoverageDimension(Enum):
    """覆盖度维度"""
    FUNCTIONAL = "functional"      # 功能覆盖
    PATH = "path"                  # 路径覆盖
    RISK = "risk"                  # 风险覆盖
    TIME = "time"                  # 时间盒


@dataclass
class CoverageMetrics:
    """覆盖度指标"""
    # 功能覆盖
    total_features: int = 0
    explored_features: int = 0
    
    # 路径覆盖
    total_paths: int = 0
    explored_paths: int = 0
    
    # 风险覆盖
    critical_features: int = 0
    critical_explored: int = 0
    high_risk_features: int = 0
    high_risk_explored: int = 0
    
    # 时间盒
    planned_duration_sec: int = 0
    actual_duration_sec: int = 0


@dataclass
class ExitCriteria:
    """退出标准"""
    min_functional_coverage: float = 0.7    # 最低功能覆盖度
    min_risk_coverage: float = 0.8          # 最低风险覆盖度（高风险功能）
    max_duration_sec: int = 1800            # 最大探索时间（30分钟）
    min_defects_found: int = 0              # 最少发现缺陷数
    require_all_critical: bool = True       # 是否要求探索所有极高风险功能


class CoverageModel:
    """覆盖度模型 - 评估探索覆盖度和退出标准"""
    
    def __init__(self, exit_criteria: ExitCriteria = None):
        self._criteria = exit_criteria or ExitCriteria()
        self._metrics = CoverageMetrics()
        self._explored_features: Set[str] = set()
        self._explored_paths: Set[str] = set()
        self._start_time: float = 0
        self._defect_count: int = 0
    
    def start(self, total_features: int, total_paths: int,
              critical_features: int, high_risk_features: int,
              planned_duration_sec: int = 1800):
        """开始覆盖度追踪"""
        self._start_time = time.time()
        self._metrics = CoverageMetrics(
            total_features=total_features,
            total_paths=total_paths,
            critical_features=critical_features,
            high_risk_features=high_risk_features,
            planned_duration_sec=planned_duration_sec,
        )
    
    def record_feature_explored(self, feature_name: str):
        """记录功能已探索"""
        self._explored_features.add(feature_name)
        self._metrics.explored_features = len(self._explored_features)
    
    def record_path_explored(self, path_id: str):
        """记录路径已探索"""
        self._explored_paths.add(path_id)
        self._metrics.explored_paths = len(self._explored_paths)
    
    def record_critical_explored(self, count: int = 1):
        """记录极高风险功能已探索"""
        self._metrics.critical_explored = min(
            self._metrics.critical_explored + count,
            self._metrics.critical_features
        )
    
    def record_high_risk_explored(self, count: int = 1):
        """记录高风险功能已探索"""
        self._metrics.high_risk_explored = min(
            self._metrics.high_risk_explored + count,
            self._metrics.high_risk_features
        )
    
    def record_defect(self):
        """记录发现缺陷"""
        self._defect_count += 1
    
    def get_coverage(self, dimension: CoverageDimension = None) -> float:
        """获取覆盖度"""
        if dimension is None:
            # 返回综合覆盖度
            return self._get_overall_coverage()
        
        if dimension == CoverageDimension.FUNCTIONAL:
            return self._get_functional_coverage()
        elif dimension == CoverageDimension.PATH:
            return self._get_path_coverage()
        elif dimension == CoverageDimension.RISK:
            return self._get_risk_coverage()
        elif dimension == CoverageDimension.TIME:
            return self._get_time_coverage()
        
        return 0.0
    
    def _get_functional_coverage(self) -> float:
        """获取功能覆盖度"""
        if self._metrics.total_features == 0:
            return 0.0
        return self._metrics.explored_features / self._metrics.total_features
    
    def _get_path_coverage(self) -> float:
        """获取路径覆盖度"""
        if self._metrics.total_paths == 0:
            return 0.0
        return self._metrics.explored_paths / self._metrics.total_paths
    
    def _get_risk_coverage(self) -> float:
        """获取风险覆盖度（高风险功能覆盖比例）"""
        total_risk = self._metrics.critical_features + self._metrics.high_risk_features
        explored_risk = self._metrics.critical_explored + self._metrics.high_risk_explored
        
        if total_risk == 0:
            return 1.0  # 没有高风险功能，视为完全覆盖
        
        return explored_risk / total_risk
    
    def _get_time_coverage(self) -> float:
        """获取时间盒覆盖度"""
        if self._metrics.planned_duration_sec == 0:
            return 1.0
        
        elapsed = time.time() - self._start_time
        return min(elapsed / self._metrics.planned_duration_sec, 1.0)
    
    def _get_overall_coverage(self) -> float:
        """获取综合覆盖度"""
        functional = self._get_functional_coverage()
        risk = self._get_risk_coverage()
        
        # 功能覆盖 40%，风险覆盖 60%
        return functional * 0.4 + risk * 0.6
    
    def should_stop(self) -> Dict[str, Any]:
        """判断是否应该停止探索
        
        使用组合条件判断：
        1. 时间盒到期 且 风险覆盖达标 → 停止
        2. 所有极高风险功能已探索 → 停止
        3. 发现最少缺陷数 → 停止
        4. 功能覆盖度达标 → 停止
        
        Returns:
            包含 should_stop 原因的字典
        """
        reasons = []
        
        # 获取各项指标
        functional_coverage = self._get_functional_coverage()
        risk_coverage = self._get_risk_coverage()
        elapsed = time.time() - self._start_time
        
        # 条件1: 时间盒到期 且 风险覆盖达标
        time_expired = elapsed >= self._criteria.max_duration_sec
        risk_met = risk_coverage >= self._criteria.min_risk_coverage
        
        if time_expired and risk_met:
            reasons.append(f"时间盒到期({elapsed:.0f}秒) 且 风险覆盖达标({risk_coverage:.0%})")
        
        # 条件2: 所有极高风险功能已探索
        if self._criteria.require_all_critical:
            if self._metrics.critical_features > 0:
                if self._metrics.critical_explored >= self._metrics.critical_features:
                    reasons.append("所有极高风险功能已探索")
        
        # 条件3: 发现最少缺陷数
        if self._criteria.min_defects_found > 0 and self._defect_count >= self._criteria.min_defects_found:
            reasons.append(f"发现 {self._defect_count} 个缺陷")
        
        # 条件4: 功能覆盖度达标
        if functional_coverage >= self._criteria.min_functional_coverage:
            reasons.append(f"功能覆盖度达到 {functional_coverage:.0%}")
        
        should_stop = len(reasons) > 0
        
        return {
            "should_stop": should_stop,
            "reasons": reasons,
            "metrics": self.get_metrics_summary(),
        }
    
    def get_metrics_summary(self) -> Dict[str, Any]:
        """获取指标摘要"""
        elapsed = time.time() - self._start_time if self._start_time > 0 else 0
        
        return {
            "functional_coverage": f"{self._get_functional_coverage():.0%}",
            "path_coverage": f"{self._get_path_coverage():.0%}",
            "risk_coverage": f"{self._get_risk_coverage():.0%}",
            "overall_coverage": f"{self._get_overall_coverage():.0%}",
            "elapsed_seconds": int(elapsed),
            "defects_found": self._defect_count,
            "features_explored": f"{self._metrics.explored_features}/{self._metrics.total_features}",
            "critical_explored": f"{self._metrics.critical_explored}/{self._metrics.critical_features}",
        }
