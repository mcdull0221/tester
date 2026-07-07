"""AgentLoop 单元测试"""
import pytest
from src.core.explorer.agent_loop import AgentLoop, Observation, Decision, ActionResult, Reflection


def test_agent_loop_creation():
    """测试创建 Agent Loop"""
    loop = AgentLoop()
    assert loop._iteration == 0
    assert loop._phase.value == "observe"


def test_heuristic_think():
    """测试启发式思考"""
    loop = AgentLoop()
    observation = Observation(
        url="https://example.com",
        page_type="list",
        page_summary="测试页面",
        key_elements=[{"text": "按钮A", "type": "button"}]
    )
    decision = loop._heuristic_think(observation)
    assert decision.action == "click"
    assert "按钮A" in decision.target


def test_heuristic_think_no_elements():
    """测试无元素时的启发式思考"""
    loop = AgentLoop()
    observation = Observation(
        url="https://example.com",
        page_type="list",
        page_summary="测试页面",
        key_elements=[]
    )
    decision = loop._heuristic_think(observation)
    assert decision.action == "scroll"


def test_plan():
    """测试规划"""
    loop = AgentLoop()
    decision = Decision(
        action="click",
        target="按钮A",
        reason="测试"
    )
    loop._plan(decision)
    assert len(loop._current_plan) == 2
    assert loop._current_plan[0]["action"] == "click"


def test_reflect_success():
    """测试成功反思"""
    loop = AgentLoop()
    observation = Observation(
        url="https://example.com",
        page_type="list",
        page_summary="测试页面",
        key_elements=[]
    )
    decision = Decision(action="click", target="按钮A", reason="测试")
    action_result = ActionResult(
        action="click",
        target="按钮A",
        success=True,
        result_url="https://example.com/new"
    )
    reflection = loop._reflect(observation, decision, action_result)
    assert len(reflection.what_worked) > 0


def test_reflect_failure():
    """测试失败反思"""
    loop = AgentLoop()
    observation = Observation(
        url="https://example.com",
        page_type="list",
        page_summary="测试页面",
        key_elements=[]
    )
    decision = Decision(action="click", target="按钮A", reason="测试")
    action_result = ActionResult(
        action="click",
        target="按钮A",
        success=False,
        error="元素不存在"
    )
    reflection = loop._reflect(observation, decision, action_result)
    assert len(reflection.what_failed) > 0


def test_should_stop():
    """测试停止条件"""
    loop = AgentLoop()
    loop._iteration = 20
    assert loop._should_stop() is True


def test_should_stop_consecutive_failures():
    """测试连续失败停止条件"""
    loop = AgentLoop()
    loop._actions = [
        ActionResult(action="click", target="A", success=False),
        ActionResult(action="click", target="B", success=False),
        ActionResult(action="click", target="C", success=False),
    ]
    assert loop._should_stop() is True


def test_get_summary():
    """测试获取总结"""
    loop = AgentLoop()
    loop._iteration = 5
    loop._actions = [
        ActionResult(action="click", target="A", success=True),
        ActionResult(action="click", target="B", success=False),
    ]
    summary = loop.get_summary()
    assert summary["iterations"] == 5
    assert summary["total_actions"] == 2
    assert summary["successful_actions"] == 1


def test_update_knowledge_base():
    """测试更新知识库"""
    loop = AgentLoop()
    observation = Observation(
        url="https://example.com",
        page_type="list",
        page_summary="测试页面",
        key_elements=[{"text": "按钮A", "type": "button"}]
    )
    decision = Decision(action="click", target="按钮A", reason="测试")
    action_result = ActionResult(action="click", target="按钮A", success=True)
    
    loop._update_knowledge_base(observation, decision, action_result, Reflection([], [], [], []))
    
    assert "list" in loop._knowledge_base["page_types"]
    assert "按钮A" in loop._knowledge_base["element_effectiveness"]
