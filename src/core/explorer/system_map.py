from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable

@dataclass
class PageModule:
    """页面所属模块"""
    name: str
    source: str  # "rule" or "vl"

@dataclass
class SystemModule:
    """系统模块"""
    name: str
    pages: List[str] = field(default_factory=list)
    explored: bool = False

class SystemMap:
    """系统理解模型：URL 规则推断 + VL 辅助"""
    
    def __init__(self):
        self.modules: Dict[str, SystemModule] = {}
        self._url_patterns: Dict[str, str] = {
            "/order/": "订单管理",
            "/user/": "用户管理",
            "/product/": "商品管理",
            "/settings/": "系统设置",
            "/dashboard": "仪表盘",
            "/login": "登录",
        }
        self._vl_callback: Optional[Callable] = None
    
    def set_vl_callback(self, callback: Callable):
        """设置 VL 回调函数"""
        self._vl_callback = callback
    
    def classify_url(self, url: str) -> PageModule:
        """从 URL 推断模块（规则优先）"""
        # 1. 规则推断
        for pattern, module_name in self._url_patterns.items():
            if pattern in url:
                return PageModule(name=module_name, source="rule")
        
        # 2. VL 辅助（规则无法匹配时）
        if self._vl_callback:
            module_name = self._vl_callback(url)
            return PageModule(name=module_name, source="vl")
        
        # 3. 默认
        return PageModule(name="未知模块", source="default")
    
    def update_from_page(self, page_info: dict):
        """从页面信息更新地图"""
        url = page_info.get("url", "")
        module = self.classify_url(url)
        
        if module.name not in self.modules:
            self.modules[module.name] = SystemModule(name=module.name)
        
        if url not in self.modules[module.name].pages:
            self.modules[module.name].pages.append(url)
    
    def get_unexplored_modules(self) -> List[SystemModule]:
        """获取未探索的模块"""
        return [m for m in self.modules.values() if not m.explored]
    
    def mark_module_explored(self, module_name: str):
        """标记模块已探索"""
        if module_name in self.modules:
            self.modules[module_name].explored = True
