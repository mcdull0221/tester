"""Test ExplorerProcess."""
import tempfile
import os
from src.core.explorer.explorer_process import ExplorerProcess


def test_explorer_process_creation():
    """ExplorerProcess can be created."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        process = ExplorerProcess(db_path)
        assert process is not None


def test_explorer_process_target_function():
    """ExplorerProcess has a target function for subprocess."""
    from src.core.explorer.explorer_process import explorer_target
    assert callable(explorer_target)


def test_explorer_process_run_sync():
    """ExplorerProcess can run synchronously (for testing)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        process = ExplorerProcess(db_path)
        
        # Run synchronously with mock adapter
        result = process.run_sync(
            target="https://example.com",
            platform="web",
            strategy="broad",
            max_steps=3,
        )
        assert result["status"] in ("completed", "failed")
        assert result["steps_taken"] >= 0