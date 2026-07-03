from dataclasses import dataclass, field
from typing import List, Optional

@dataclass
class DecisionContext:
    """决策上下文"""
    current_flow_id: Optional[str] = None
    key_elements: List[dict] = field(default_factory=list)
    unexplored_modules: List[str] = field(default_factory=list)
    unclicked_buttons: List[str] = field(default_factory=list)
    has_back_button: bool = False
    consecutive_no_new: int = 0

class HeuristicRules:
    """启发式规则库"""
    
    def apply(self, context: DecisionContext) -> Optional[str]:
        """应用启发式规则，返回决策或 None"""
        
        # R1: 当前在 Flow 中 + 有"下一步"按钮
        if context.current_flow_id:
            next_button = self._find_button(context.key_elements, ["下一步", "继续", "下一页"])
            if next_button:
                return f"点击「{next_button['text']}」按钮"
        
        # R2: 当前在 Flow 中 + 流程完成（有提交/保存按钮）
        if context.current_flow_id:
            submit_button = self._find_button(context.key_elements, ["提交", "保存", "确认"])
            if submit_button:
                return f"点击「{submit_button['text']}」按钮完成流程"
        
        # R3: 有未探索的模块
        if context.unexplored_modules:
            return f"导航到 {context.unexplored_modules[0]} 模块"
        
        # R4: 当前页面有未点击的按钮
        if context.unclicked_buttons:
            return f"点击「{context.unclicked_buttons[0]}」按钮"
        
        # R5: 当前页面所有按钮都点过，返回上级
        if context.has_back_button:
            return "点击后退按钮，返回上一个页面"
        
        # R6: 连续 3 次无新发现，需要 VL 分析
        if context.consecutive_no_new >= 3:
            return None  # 返回 None 表示需要 VL 分析
        
        return None
    
    def _find_button(self, elements: List[dict], keywords: List[str]) -> Optional[dict]:
        """在元素列表中查找匹配关键词的按钮"""
        for elem in elements:
            if elem.get("type") in ["button", "link"]:
                text = elem.get("text", "")
                if any(kw in text for kw in keywords):
                    return elem
        return None
