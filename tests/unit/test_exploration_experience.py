"""ExplorationExperience 单元测试"""
import pytest
from src.core.explorer.exploration_experience import ExplorationExperience, PageDiscovery, FeatureDiscovery


def test_create_experience():
    """测试创建探索经验"""
    exp = ExplorationExperience()
    assert len(exp.pages) == 0
    assert len(exp.features) == 0
    assert len(exp.operations) == 0


def test_add_page():
    """测试添加页面"""
    exp = ExplorationExperience()
    exp.add_page(
        url="https://example.com/order/list",
        page_type="list",
        title="订单列表",
        module="订单管理",
        importance=0.8,
        element_count=10
    )
    assert len(exp.pages) == 1
    assert "订单管理" in exp.modules


def test_add_feature():
    """测试添加功能"""
    exp = ExplorationExperience()
    exp.add_page("https://example.com/order/list", "list", "订单列表", "订单管理")
    exp.add_feature("创建订单", "https://example.com/order/list", "button", "订单管理")
    assert len(exp.features) == 1
    assert "创建订单" in exp.modules["订单管理"]["features"]


def test_add_operation():
    """测试添加操作结果"""
    exp = ExplorationExperience()
    exp.add_operation("click", "创建订单", True, "https://example.com/order/list", "https://example.com/order/create")
    assert len(exp.operations) == 1
    assert exp.operations[0].success is True


def test_add_issue():
    """测试添加问题"""
    exp = ExplorationExperience()
    exp.add_issue("按钮无响应", "P1", "https://example.com/order/list", "点击创建按钮无反应")
    assert len(exp.issues) == 1
    assert exp.issues[0]["severity"] == "P1"


def test_get_module_summary():
    """测试获取模块摘要"""
    exp = ExplorationExperience()
    exp.add_page("https://example.com/order/list", "list", "订单列表", "订单管理")
    exp.add_page("https://example.com/order/create", "form", "创建订单", "订单管理")
    exp.add_page("https://example.com/user/list", "list", "用户列表", "用户管理")
    
    summary = exp.get_module_summary()
    assert "订单管理" in summary
    assert "用户管理" in summary
    assert summary["订单管理"]["page_count"] == 2


def test_get_operation_stats():
    """测试获取操作统计"""
    exp = ExplorationExperience()
    exp.add_operation("click", "按钮A", True, "url1", "url2")
    exp.add_operation("click", "按钮B", False, "url1", "url1", "元素不存在")
    exp.add_operation("scroll", "", True, "url1", "url1")
    
    stats = exp.get_operation_stats()
    assert stats["total"] == 3
    assert stats["success_count"] == 2
    assert stats["success_rate"] == 2/3


def test_merge():
    """测试合并经验"""
    exp1 = ExplorationExperience()
    exp1.add_page("https://example.com/order/list", "list", "订单列表", "订单管理")
    exp1.add_operation("click", "按钮A", True, "url1", "url2")
    
    exp2 = ExplorationExperience()
    exp2.add_page("https://example.com/user/list", "list", "用户列表", "用户管理")
    exp2.add_operation("click", "按钮B", True, "url1", "url2")
    
    exp1.merge(exp2)
    assert len(exp1.pages) == 2
    assert len(exp1.operations) == 2


def test_to_dict_and_from_dict():
    """测试字典转换"""
    exp = ExplorationExperience()
    exp.add_page("https://example.com/order/list", "list", "订单列表", "订单管理")
    exp.add_operation("click", "按钮A", True, "url1", "url2")
    
    data = exp.to_dict()
    exp2 = ExplorationExperience.from_dict(data)
    
    assert len(exp2.pages) == 1
    assert len(exp2.operations) == 1
