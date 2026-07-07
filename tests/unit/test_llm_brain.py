"""LLMBrain 单元测试"""
import pytest
from src.core.explorer.llm_brain import LLMBrain, BrainContext, Tool


def test_brain_creation():
    """测试创建大脑"""
    brain = LLMBrain()
    state = brain.get_state()
    assert state["state"] == "idle"
    assert state["memory_size"] == 0
    assert state["learning_data_size"] == 0


def test_register_tool():
    """测试注册工具"""
    brain = LLMBrain()
    tool = Tool(
        name="click",
        description="点击页面元素",
        parameters={"text": "string"},
        callback=lambda x: x
    )
    brain.register_tool(tool)
    state = brain.get_state()
    assert state["tools_count"] == 1


def test_think_with_heuristic():
    """测试启发式思考"""
    brain = LLMBrain()
    context = BrainContext(
        current_url="https://example.com",
        page_type="list",
        key_elements=[{"text": "按钮A", "type": "button"}]
    )
    result = brain.think(context)
    assert "按钮A" in result


def test_think_with_llm():
    """测试 LLM 思考"""
    def mock_llm(prompt):
        return '{"action": "click", "target": "按钮A", "reason": "测试"}'
    
    brain = LLMBrain(llm_callback=mock_llm)
    context = BrainContext(
        current_url="https://example.com",
        page_type="list",
        key_elements=[{"text": "按钮A", "type": "button"}]
    )
    result = brain.think(context)
    assert "点击" in result


def test_plan():
    """测试规划"""
    def mock_llm(prompt):
        return '{"steps": [{"action": "click", "target": "按钮A"}, {"action": "click", "target": "按钮B"}]}'
    
    brain = LLMBrain(llm_callback=mock_llm)
    brain._context = BrainContext(current_url="https://example.com")
    plan = brain.plan("测试按钮功能")
    assert plan.goal == "测试按钮功能"
    assert len(plan.steps) == 2


def test_observe():
    """测试观察"""
    brain = LLMBrain()
    brain.observe({
        "action": "点击按钮A",
        "success": True,
        "feedback": "页面跳转成功"
    })
    memory = brain.get_memory()
    assert len(memory) == 1
    assert memory[0]["action"] == "点击按钮A"


def test_learn():
    """测试学习"""
    brain = LLMBrain()
    brain._learning_data = [
        {"action": "点击按钮A", "success": True},
        {"action": "点击按钮B", "success": False},
        {"action": "点击按钮A", "success": True},
    ]
    brain.learn()
    state = brain.get_state()
    assert state["memory_size"] == 0  # learn 不影响 memory
    assert state["learning_data_size"] == 3


def test_get_state():
    """测试获取状态"""
    brain = LLMBrain()
    state = brain.get_state()
    assert "state" in state
    assert "memory_size" in state
    assert "learning_data_size" in state
    assert "current_plan" in state
    assert "tools_count" in state
