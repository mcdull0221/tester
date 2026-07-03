from typing import Callable, Optional
from src.core.explorer.heuristic_rules import HeuristicRules, DecisionContext
from src.core.explorer.vl_quota_manager import VLQuotaManager

class DecisionEngine:
    """统一的决策引擎，包含启发式规则和 VL 分析两种模式"""
    
    def __init__(self, vl_callback: Optional[Callable] = None, base_quota: int = 30):
        self._heuristic_rules = HeuristicRules()
        self._quota_manager = VLQuotaManager(base_quota)
        self._vl_callback = vl_callback
    
    def decide(self, context: DecisionContext) -> str:
        """
        决策流程：
        1. 应用启发式规则（<100ms）
        2. 启发式规则无法决策 → 检查 VL 配额
        3. 配额充足 → 调用 VL 深度分析
        4. 配额不足 → 降级到基础策略
        """
        
        # Level 1: 启发式规则
        decision = self._heuristic_rules.apply(context)
        if decision:
            return decision
        
        # Level 2: VL 深度分析（受配额限制）
        if self._vl_callback and self._quota_manager.should_use_vl(context):
            self._quota_manager.record_usage()
            return self._vl_callback(context)
        
        # Level 3: 降级策略
        return self._fallback_strategy(context)
    
    def _fallback_strategy(self, context: DecisionContext) -> str:
        """降级策略"""
        if context.has_back_button:
            return "点击后退按钮，返回上一个页面"
        return "向下滚动页面查看更多内容"
