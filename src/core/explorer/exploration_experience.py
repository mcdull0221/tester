"""探索经验 - 阶段间传递的探索知识"""
from dataclasses import dataclass, field
from typing import Dict, List, Set, Any, Optional
import time


@dataclass
class PageDiscovery:
    """页面发现"""
    url: str
    page_type: str
    title: str
    module: str  # 所属模块
    importance: float  # 重要性评分 0-1
    element_count: int
    discovered_at: float = 0.0


@dataclass
class FeatureDiscovery:
    """功能发现"""
    name: str
    url: str
    feature_type: str  # button/link/menu/form
    module: str
    success_rate: float  # 操作成功率
    test_cases: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class OperationResult:
    """操作结果"""
    action: str
    target: str
    success: bool
    page_url: str
    result_url: str
    error: str = ""


class ExplorationExperience:
    """探索经验 - 阶段间传递的探索知识
    
    包含：
    1. 页面发现：已访问的页面及其属性
    2. 功能发现：发现的功能及其测试用例
    3. 操作结果：操作的成功/失败记录
    4. 系统理解：模块结构、页面关系
    5. 问题发现：发现的缺陷和问题
    """
    
    def __init__(self):
        self.pages: Dict[str, PageDiscovery] = {}
        self.features: Dict[str, FeatureDiscovery] = {}
        self.operations: List[OperationResult] = []
        self.modules: Dict[str, Dict[str, Any]] = {}
        self.issues: List[Dict[str, Any]] = []
        self.created_at: float = time.time()
    
    def add_page(self, url: str, page_type: str, title: str, module: str,
                 importance: float = 0.5, element_count: int = 0):
        """添加页面发现"""
        self.pages[url] = PageDiscovery(
            url=url,
            page_type=page_type,
            title=title,
            module=module,
            importance=importance,
            element_count=element_count,
            discovered_at=time.time()
        )
        
        # 更新模块信息
        if module not in self.modules:
            self.modules[module] = {"pages": [], "features": []}
        if url not in self.modules[module]["pages"]:
            self.modules[module]["pages"].append(url)
    
    def add_feature(self, name: str, url: str, feature_type: str, module: str):
        """添加功能发现"""
        self.features[f"{url}:{name}"] = FeatureDiscovery(
            name=name,
            url=url,
            feature_type=feature_type,
            module=module,
            success_rate=0.0
        )
        
        # 更新模块信息
        if module in self.modules:
            if name not in self.modules[module]["features"]:
                self.modules[module]["features"].append(name)
    
    def add_operation(self, action: str, target: str, success: bool,
                      page_url: str, result_url: str, error: str = ""):
        """添加操作结果"""
        self.operations.append(OperationResult(
            action=action,
            target=target,
            success=success,
            page_url=page_url,
            result_url=result_url,
            error=error
        ))
    
    def add_issue(self, title: str, severity: str, page_url: str, description: str):
        """添加问题发现"""
        self.issues.append({
            "title": title,
            "severity": severity,
            "page_url": page_url,
            "description": description,
            "discovered_at": time.time()
        })
    
    def get_module_summary(self) -> Dict[str, Any]:
        """获取模块摘要"""
        return {
            module: {
                "page_count": len(info["pages"]),
                "feature_count": len(info["features"]),
                "pages": info["pages"][:5],  # 只返回前 5 个页面
            }
            for module, info in self.modules.items()
        }
    
    def get_unexplored_features(self, module: str = None) -> List[FeatureDiscovery]:
        """获取未探索的功能"""
        features = list(self.features.values())
        if module:
            features = [f for f in features if f.module == module]
        return [f for f in features if f.success_rate == 0]
    
    def get_high_value_pages(self, limit: int = 5) -> List[PageDiscovery]:
        """获取高价值页面"""
        pages = list(self.pages.values())
        pages.sort(key=lambda p: p.importance, reverse=True)
        return pages[:limit]
    
    def get_operation_stats(self) -> Dict[str, Any]:
        """获取操作统计"""
        if not self.operations:
            return {"total": 0, "success_rate": 0}
        
        total = len(self.operations)
        success_count = sum(1 for op in self.operations if op.success)
        
        return {
            "total": total,
            "success_count": success_count,
            "success_rate": success_count / total if total > 0 else 0,
            "by_action": self._count_by_action(),
        }
    
    def _count_by_action(self) -> Dict[str, int]:
        """按操作类型统计"""
        counts = {}
        for op in self.operations:
            counts[op.action] = counts.get(op.action, 0) + 1
        return counts
    
    def merge(self, other: 'ExplorationExperience'):
        """合并另一个探索经验"""
        # 合并页面
        self.pages.update(other.pages)
        
        # 合并功能
        self.features.update(other.features)
        
        # 合并操作
        self.operations.extend(other.operations)
        
        # 合并模块
        for module, info in other.modules.items():
            if module not in self.modules:
                self.modules[module] = {"pages": [], "features": []}
            self.modules[module]["pages"].extend(info["pages"])
            self.modules[module]["features"].extend(info["features"])
        
        # 合并问题
        self.issues.extend(other.issues)
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典"""
        return {
            "pages": {url: p.__dict__ for url, p in self.pages.items()},
            "features": {k: f.__dict__ for k, f in self.features.items()},
            "operations": [op.__dict__ for op in self.operations[-20:]],  # 只返回最近 20 个操作
            "modules": self.get_module_summary(),
            "issues": self.issues[-10:],  # 只返回最近 10 个问题
            "stats": self.get_operation_stats(),
        }
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ExplorationExperience':
        """从字典创建"""
        exp = cls()
        
        # 恢复页面
        for url, p_data in data.get("pages", {}).items():
            exp.pages[url] = PageDiscovery(**p_data)
        
        # 恢复功能
        for k, f_data in data.get("features", {}).items():
            exp.features[k] = FeatureDiscovery(**f_data)
        
        # 恢复操作
        for op_data in data.get("operations", []):
            exp.operations.append(OperationResult(**op_data))
        
        # 恢复问题
        exp.issues = data.get("issues", [])
        
        return exp
