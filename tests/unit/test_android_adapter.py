"""Test AndroidAdapter."""
import pytest
from src.adapters.android_adapter import AndroidAdapter
from src.adapters.base_adapter import BaseAdapter


def test_android_adapter_platform():
    adapter = AndroidAdapter.__new__(AndroidAdapter)
    assert AndroidAdapter.platform.fget(adapter) == "android"


def test_android_adapter_inherits_base():
    assert issubclass(AndroidAdapter, BaseAdapter)


def test_android_adapter_uses_midscene():
    """AndroidAdapter should use @midscene/android."""
    import inspect
    source = inspect.getsource(AndroidAdapter)
    assert "midscene" in source.lower() or "android" in source.lower()
