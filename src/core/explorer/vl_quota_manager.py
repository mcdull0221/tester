from src.core.explorer.heuristic_rules import DecisionContext

class VLQuotaManager:
    """动态 VL 调用配额管理"""
    
    def __init__(self, base_quota: int = 30):
        self._base_quota = base_quota
        self._used = 0
    
    def should_use_vl(self, context: DecisionContext) -> bool:
        """判断是否应该使用 VL"""
        # 1. 基础配额检查
        if self._used >= self._base_quota:
            return False
        
        # 2. 动态调整：简单页面减少调用
        page_complexity = self._estimate_complexity(context)
        if page_complexity == "simple" and self._used > self._base_quota * 0.5:
            return False
        
        return True
    
    def record_usage(self):
        """记录一次 VL 调用"""
        self._used += 1
    
    def _estimate_complexity(self, context: DecisionContext) -> str:
        """估算页面复杂度"""
        element_count = len(context.key_elements)
        if element_count < 10:
            return "simple"
        elif element_count < 30:
            return "medium"
        else:
            return "complex"
