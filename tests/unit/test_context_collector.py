"""ContextCollector 单元测试"""
import pytest
from src.core.explorer.context_collector import ContextCollector, ExplorationContext


def test_collect_basic_context():
    """测试基本上下文采集"""
    collector = ContextCollector()
    context = collector.collect(
        "https://app.example.com/admin/dashboard",
        {"username": "test_user", "password": "test_password"}
    )
    
    assert context.environment.base_url == "https://app.example.com/admin/dashboard"
    assert context.account.username == "test_user"
    assert context.account.password == "test_password"


def test_collect_with_requirements():
    """测试带需求的上下文采集"""
    collector = ContextCollector()
    context = collector.collect(
        "https://example.com",
        {
            "username": "test_user",
            "password": "pass123",
            "role": "admin",
            "environment": "staging",
            "version": "1.0.0",
            "pre_data_required": True,
            "pre_data_description": "需要创建测试订单",
            "dependencies": [
                {"name": "支付服务", "url": "https://pay.example.com", "status": "available"}
            ]
        }
    )
    
    assert context.account.role == "admin"
    assert context.environment.environment == "staging"
    assert context.environment.version == "1.0.0"
    assert context.data.pre_data_required is True
    assert len(context.dependency.services) == 1


def test_validate_missing_url():
    """测试验证缺少 URL"""
    collector = ContextCollector()
    collector.collect("", {"username": "admin"})
    
    issues = collector.validate()
    assert "缺少目标 URL" in issues


def test_validate_missing_account():
    """测试验证缺少账号"""
    collector = ContextCollector()
    collector.collect("https://example.com", {})
    
    issues = collector.validate()
    assert "缺少登录账号" in issues


def test_validate_dependency_unavailable():
    """测试验证依赖服务不可用"""
    collector = ContextCollector()
    collector.collect(
        "https://example.com",
        {
            "username": "admin",
            "dependencies": [
                {"name": "支付服务", "status": "unavailable"}
            ]
        }
    )
    
    issues = collector.validate()
    assert any("支付服务" in issue for issue in issues)


def test_get_summary():
    """测试获取摘要"""
    collector = ContextCollector()
    collector.collect(
        "https://example.com",
        {"username": "admin", "role": "admin"}
    )
    
    summary = collector.get_summary()
    assert summary["account"]["username"] == "admin"
    assert summary["account"]["role"] == "admin"
    assert "collection_time_ms" in summary
