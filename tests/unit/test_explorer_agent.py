"""Test ExplorerAgent."""
import tempfile
import os
from src.core.explorer.explorer_agent import ExplorerAgent, StopConditions
from src.adapters.base_adapter import BaseAdapter


class MockAdapter(BaseAdapter):
    """Mock adapter for testing."""

    def __init__(self):
        self._connected = False
        self._screenshot_count = 0

    @property
    def platform(self) -> str:
        return "mock"

    def connect(self, target: str, **kwargs) -> bool:
        self._connected = True
        return True

    def screenshot(self) -> bytes:
        self._screenshot_count += 1
        return b"fake_png"

    def act(self, action: str, target: str, value: str = "") -> bool:
        return True

    def get_page_info(self) -> dict:
        return {"title": "Mock", "url": "http://mock.com", "platform": "mock"}

    def wait_for_stable(self, timeout_ms: int = 3000):
        pass

    def disconnect(self):
        self._connected = False

    def act_planning(self, prompt: str) -> dict:
        return {"ok": True}

    def query_page(self, question: str) -> dict:
        return {"page_type": "list_page", "page_summary": "test page", "key_elements": [{"text": "test", "type": "button"}]}

    def act_instant(self, action_type: str, target: str, value: str = "") -> dict:
        return {"ok": True}


def test_stop_conditions_defaults():
    sc = StopConditions()
    assert sc.coverage_stop is True
    assert sc.saturation_steps == 10
    assert sc.max_steps == 100


def test_explorer_agent_creation():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        agent = ExplorerAgent(db_path=db_path)
        assert agent is not None


def test_explorer_agent_connect():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        agent = ExplorerAgent(db_path=db_path)
        adapter = MockAdapter()
        result = agent.connect(adapter, "http://test.com")
        assert result is True


def test_explorer_agent_explore_with_requirements():
    """ExplorerAgent can explore with requirements context."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        agent = ExplorerAgent(db_path=db_path)
        agent._stop.max_steps = 2

        agent.connect(MockAdapter(), "http://test.com")

        requirements = {
            "functional_points": ["用户可以搜索商品", "用户可以下单购买"],
            "acceptance_criteria": ["搜索框应支持关键词搜索"],
        }

        results = agent.explore("http://test.com", requirements=requirements)
        assert "gaps_found" in results
        assert "cases_generated" in results
        assert "path_id" in results

        # Cleanup: close store to release SQLite file lock
        if agent._store:
            agent._store.close()
