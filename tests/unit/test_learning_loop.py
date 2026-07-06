"""LearningLoop 单元测试"""
import pytest
from src.core.explorer.learning_loop import LearningLoop, LearningPhase, LearningInsight


def test_start_learning_loop():
    """测试开始学习循环"""
    loop = LearningLoop()
    loop.start({"initial": "context"})
    
    state = loop.get_state()
    assert state["current_phase"] == "understand"
    assert state["total_iterations"] == 0


def test_iterate_through_phases():
    """测试迭代通过各阶段"""
    loop = LearningLoop()
    loop.start()
    
    # 第一次迭代
    result = loop.iterate({
        "page_info": {"url": "/test", "page_type": "list"},
        "instruction": "点击按钮",
        "success": True,
    })
    
    state = loop.get_state()
    assert state["total_iterations"] == 1


def test_discover_new_feature():
    """测试发现新功能"""
    loop = LearningLoop()
    loop.start()
    
    # 模拟发现新元素
    result = loop.iterate({
        "observation": {
            "page_changed": True,
            "new_elements": [{"text": "新按钮", "type": "button"}],
            "error_occurred": False,
        },
        "instruction": "点击菜单",
        "success": True,
        "judgment": {"consensus": "pass", "passed_count": 3, "total": 3},
    })
    
    insights = loop.get_insights()
    assert len(insights) > 0
    assert any(i["insight_type"] == "new_feature" for i in insights)


def test_discover_new_risk():
    """测试发现新风险"""
    loop = LearningLoop()
    loop.start()
    
    # 模拟操作失败
    result = loop.iterate({
        "observation": {
            "page_changed": False,
            "new_elements": [],
            "error_occurred": False,
        },
        "instruction": "点击提交",
        "success": True,
        "judgment": {"consensus": "fail", "passed_count": 0, "total": 3},
    })
    
    insights = loop.get_insights()
    assert any(i["insight_type"] == "new_risk" for i in insights)


def test_discover_new_boundary():
    """测试发现新边界"""
    loop = LearningLoop()
    loop.start()
    
    # 模拟错误发生
    result = loop.iterate({
        "observation": {
            "page_changed": False,
            "new_elements": [],
            "error_occurred": True,
            "error_message": "元素不存在",
        },
        "instruction": "点击不存在的按钮",
        "success": False,
        "judgment": {"consensus": "fail", "passed_count": 0, "total": 3},
    })
    
    insights = loop.get_insights()
    assert any(i["insight_type"] == "new_boundary" for i in insights)


def test_adjustments_generated():
    """测试生成调整建议"""
    loop = LearningLoop()
    loop.start()
    
    # 模拟发现新功能
    loop.iterate({
        "observation": {
            "page_changed": True,
            "new_elements": [{"text": "导出按钮", "type": "button"}],
            "error_occurred": False,
        },
        "instruction": "查看列表",
        "success": True,
        "judgment": {"consensus": "pass", "passed_count": 3, "total": 3},
    })
    
    adjustments = loop.get_adjustments()
    assert len(adjustments) > 0
    assert any("导出按钮" in adj for adj in adjustments)


def test_cycle_completes():
    """测试循环完成"""
    loop = LearningLoop()
    loop.start()
    
    result = loop.iterate({
        "observation": {"page_changed": False, "new_elements": [], "error_occurred": False},
        "instruction": "测试",
        "success": True,
        "judgment": {"consensus": "pass", "passed_count": 3, "total": 3},
    })
    
    assert result.get("cycle_complete") is True
    assert loop.get_state()["current_phase"] == "understand"


def test_multiple_iterations():
    """测试多次迭代"""
    loop = LearningLoop()
    loop.start()
    
    for i in range(5):
        loop.iterate({
            "observation": {"page_changed": False, "new_elements": [], "error_occurred": False},
            "instruction": f"操作{i}",
            "success": True,
            "judgment": {"consensus": "pass", "passed_count": 3, "total": 3},
        })
    
    state = loop.get_state()
    assert state["total_iterations"] == 5
