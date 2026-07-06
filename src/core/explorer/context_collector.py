"""上下文采集器 - 探索前收集环境、账号、数据等上下文信息"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import time


@dataclass
class EnvironmentContext:
    """环境上下文"""
    version: str = ""                    # 系统版本
    environment: str = "production"      # 环境（production/staging/development）
    base_url: str = ""                   # 基础 URL
    browser: str = "chrome"              # 浏览器
    viewport: str = "1920x1080"          # 视口大小


@dataclass
class AccountContext:
    """账号上下文"""
    username: str = ""
    password: str = ""
    role: str = ""                       # 用户角色（admin/user/guest）
    permissions: List[str] = field(default_factory=list)  # 权限列表


@dataclass
class DataContext:
    """数据上下文"""
    pre_data_required: bool = False      # 是否需要预置数据
    pre_data_description: str = ""       # 预置数据描述
    test_data: Dict[str, Any] = field(default_factory=dict)  # 测试数据


@dataclass
class DependencyContext:
    """依赖服务上下文"""
    services: List[Dict[str, Any]] = field(default_factory=list)  # 依赖服务列表
    # 每个服务: {"name": "支付服务", "url": "...", "status": "available"}


@dataclass
class ExplorationContext:
    """完整探索上下文"""
    environment: EnvironmentContext = field(default_factory=EnvironmentContext)
    account: AccountContext = field(default_factory=AccountContext)
    data: DataContext = field(default_factory=DataContext)
    dependency: DependencyContext = field(default_factory=DependencyContext)
    collected_at: float = 0.0
    collection_time_ms: int = 0


class ContextCollector:
    """上下文采集器 - 探索前收集必要信息"""
    
    def __init__(self):
        self._context = ExplorationContext()
    
    def collect(self, target_url: str, requirements: Dict[str, Any] = None) -> ExplorationContext:
        """采集探索上下文
        
        Args:
            target_url: 目标 URL
            requirements: 用户提供的需求信息
        Returns:
            ExplorationContext: 完整的探索上下文
        """
        start_time = time.time()
        
        # 1. 采集环境上下文
        self._collect_environment(target_url, requirements)
        
        # 2. 采集账号上下文
        self._collect_account(requirements)
        
        # 3. 采集数据上下文
        self._collect_data(requirements)
        
        # 4. 采集依赖服务上下文
        self._collect_dependencies(requirements)
        
        # 记录采集时间
        self._context.collected_at = time.time()
        self._context.collection_time_ms = int((time.time() - start_time) * 1000)
        
        return self._context
    
    def _collect_environment(self, target_url: str, requirements: Dict[str, Any] = None):
        """采集环境上下文"""
        self._context.environment.base_url = target_url
        
        if requirements:
            self._context.environment.version = requirements.get("version", "")
            self._context.environment.environment = requirements.get("environment", "production")
            self._context.environment.browser = requirements.get("browser", "chrome")
            self._context.environment.viewport = requirements.get("viewport", "1920x1080")
    
    def _collect_account(self, requirements: Dict[str, Any] = None):
        """采集账号上下文"""
        if requirements:
            self._context.account.username = requirements.get("username", "")
            self._context.account.password = requirements.get("password", "")
            self._context.account.role = requirements.get("role", "user")
            self._context.account.permissions = requirements.get("permissions", [])
    
    def _collect_data(self, requirements: Dict[str, Any] = None):
        """采集数据上下文"""
        if requirements:
            self._context.data.pre_data_required = requirements.get("pre_data_required", False)
            self._context.data.pre_data_description = requirements.get("pre_data_description", "")
            self._context.data.test_data = requirements.get("test_data", {})
    
    def _collect_dependencies(self, requirements: Dict[str, Any] = None):
        """采集依赖服务上下文"""
        if requirements:
            self._context.dependency.services = requirements.get("dependencies", [])
    
    def get_summary(self) -> Dict[str, Any]:
        """获取上下文摘要"""
        return {
            "environment": {
                "version": self._context.environment.version,
                "environment": self._context.environment.environment,
                "base_url": self._context.environment.base_url,
            },
            "account": {
                "username": self._context.account.username,
                "role": self._context.account.role,
            },
            "data": {
                "pre_data_required": self._context.data.pre_data_required,
            },
            "dependency_count": len(self._context.dependency.services),
            "collection_time_ms": self._context.collection_time_ms,
        }
    
    def validate(self) -> List[str]:
        """验证上下文完整性，返回缺失项列表"""
        issues = []
        
        if not self._context.environment.base_url:
            issues.append("缺少目标 URL")
        
        if not self._context.account.username:
            issues.append("缺少登录账号")
        
        if self._context.data.pre_data_required and not self._context.data.pre_data_description:
            issues.append("需要预置数据但未提供描述")
        
        # 检查依赖服务状态
        for service in self._context.dependency.services:
            if service.get("status") != "available":
                issues.append(f"依赖服务 {service.get('name', '未知')} 不可用")
        
        return issues
