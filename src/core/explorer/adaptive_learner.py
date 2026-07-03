from dataclasses import dataclass, field
from typing import Dict, List
from src.core.explorer.action_feedback import ActionFeedback

@dataclass
class ButtonStats:
    """按钮统计"""
    total: int = 0
    success: int = 0

@dataclass
class PageStats:
    """页面统计"""
    new_page_count: int = 0

class AdaptiveLearner:
    """自适应学习器"""
    
    def __init__(self):
        self._button_stats: Dict[str, ButtonStats] = {}
        self._page_stats: Dict[str, PageStats] = {}
    
    def record_action_result(self, feedback: ActionFeedback):
        """每次操作后更新学习数据"""
        # 1. 更新按钮有效性
        button_key = f"{feedback.page_url}|{feedback.instruction}"
        if button_key not in self._button_stats:
            self._button_stats[button_key] = ButtonStats()
        self._button_stats[button_key].total += 1
        if feedback.success:
            self._button_stats[button_key].success += 1
        
        # 2. 更新页面重要性
        if feedback.result_url and feedback.result_url != feedback.page_url:
            if feedback.result_url not in self._page_stats:
                self._page_stats[feedback.result_url] = PageStats()
            self._page_stats[feedback.result_url].new_page_count += 1
    
    def get_element_success_rate(self, url: str, element: str) -> float:
        """获取按钮成功率"""
        key = f"{url}|{element}"
        stats = self._button_stats.get(key)
        if stats and stats.total > 0:
            return stats.success / stats.total
        return 0.5  # 默认 50%
    
    def get_page_importance(self, url: str) -> float:
        """获取页面重要性"""
        stats = self._page_stats.get(url)
        if stats:
            return stats.new_page_count
        return 0.0
    
    def get_recommendations(self, context) -> List[str]:
        """基于学习数据推荐下一步"""
        # 优先推荐高有效性的按钮
        buttons = []
        for element in context.unclicked_buttons:
            rate = self.get_element_success_rate(context.current_url, element.text)
            buttons.append((element.text, rate))
        
        buttons.sort(key=lambda x: x[1], reverse=True)
        return [b[0] for b in buttons[:3]]
