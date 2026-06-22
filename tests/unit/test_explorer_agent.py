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
