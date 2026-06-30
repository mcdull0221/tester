"""Tests for ExplorerAgent with Midscene integration."""
import sys
sys.path.insert(0, '.')
from src.core.explorer.explorer_agent import ExplorerAgent, StopConditions


def test_stop_conditions_defaults():
    sc = StopConditions()
    assert sc.max_steps == 100
    assert sc.saturation_steps == 10
    assert sc.max_wall_clock_sec == 1800


def test_stop_conditions_custom():
    sc = StopConditions(max_steps=3, saturation_steps=2, max_wall_clock_sec=10)
    assert sc.max_steps == 3
    assert sc.max_wall_clock_sec == 10


def test_explorer_agent_creation():
    agent = ExplorerAgent()
    assert agent._step_count == 0
    assert hasattr(agent, '_explore_start_time')
    assert hasattr(agent, '_discovered_pages')


def test_is_complete_steps():
    agent = ExplorerAgent()
    agent._stop = StopConditions(max_steps=2)
    agent._step_count = 2
    assert agent._is_complete() is True


def test_is_complete_saturation():
    agent = ExplorerAgent()
    agent._stop = StopConditions(saturation_steps=3)
    agent._consecutive_no_new = 3
    assert agent._is_complete() is True


def test_is_complete_wall_clock():
    import time as _time
    agent = ExplorerAgent()
    agent._stop = StopConditions(max_wall_clock_sec=1)
    agent._explore_start_time = _time.time() - 5
    assert agent._is_complete() is True


def test_is_not_complete():
    import time as _time
    agent = ExplorerAgent()
    agent._stop = StopConditions(max_steps=100, saturation_steps=10, max_wall_clock_sec=3600)
    agent._step_count = 0
    agent._consecutive_no_new = 0
    agent._explore_start_time = _time.time()
    assert agent._is_complete() is False
