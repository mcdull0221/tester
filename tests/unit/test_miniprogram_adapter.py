"""Test MiniProgramAdapter."""
import pytest
from src.adapters.miniprogram_adapter import MiniProgramAdapter
from src.adapters.base_adapter import BaseAdapter


def test_miniprogram_adapter_platform():
    adapter = MiniProgramAdapter.__new__(MiniProgramAdapter)
    assert MiniProgramAdapter.platform.fget(adapter) == "miniprogram"


def test_miniprogram_adapter_inherits_base():
    assert issubclass(MiniProgramAdapter, BaseAdapter)


def test_miniprogram_adapter_uses_adb():
    """MiniProgramAdapter should use adb for device control."""
    import inspect
    source = inspect.getsource(MiniProgramAdapter)
    assert "adb" in source.lower() or "subprocess" in source.lower()
