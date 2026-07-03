import threading
import copy
from dataclasses import dataclass, field
from typing import Optional, Dict, Set

@dataclass
class SessionState:
    """会话级别的探索状态"""
    visited_urls: Set[str] = field(default_factory=set)
    visited_texts: Set[str] = field(default_factory=set)
    current_url: str = ""
    current_flow_id: Optional[str] = None
    page_step_counts: Dict[str, int] = field(default_factory=dict)
    last_action_result: Optional[dict] = None

class StateManager:
    """会话级状态管理，只维护当前会话状态"""
    
    def __init__(self):
        self._state = SessionState()
        self._lock = threading.Lock()
    
    def record_visit(self, url: str, element_text: str = ""):
        """记录页面访问和元素点击"""
        with self._lock:
            self._state.visited_urls.add(url)
            if element_text:
                self._state.visited_texts.add(element_text)
            self._state.page_step_counts[url] = \
                self._state.page_step_counts.get(url, 0) + 1
    
    def set_current_url(self, url: str):
        """更新当前页面"""
        with self._lock:
            self._state.current_url = url
    
    def get_page_step_count(self, url: str) -> int:
        """获取指定页面的步骤计数"""
        return self._state.page_step_counts.get(url, 0)
    
    def is_element_visited(self, element_text: str) -> bool:
        """检查元素是否已点击过"""
        return element_text in self._state.visited_texts
    
    def should_explore_page(self, url: str, max_steps: int = 12) -> bool:
        """判断是否应该继续探索该页面"""
        return self._state.page_step_counts.get(url, 0) < max_steps
    
    def get_state(self) -> SessionState:
        """获取当前状态快照（只读副本）"""
        return copy.deepcopy(self._state)
