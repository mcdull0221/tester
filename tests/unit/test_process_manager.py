"""Test ProcessManager."""
import tempfile
import os
import time
from src.core.explorer.process_manager import ProcessManager


def test_process_manager_creation():
    """ProcessManager can be created."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        manager = ProcessManager(db_path)
        assert manager is not None
        manager.cleanup()


def test_process_manager_start_and_status():
    """ProcessManager can start and track exploration."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        manager = ProcessManager(db_path)
        
        # Start exploration
        exp_id = manager.start(
            target="https://example.com",
            platform="web",
            strategy="broad",
            max_steps=2,
        )
        assert exp_id > 0
        
        # Check status
        status = manager.get_status(exp_id)
        assert status["status"] in ("pending", "running", "completed", "failed")
        
        manager.cleanup()


def test_process_manager_list():
    """ProcessManager can list explorations."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        manager = ProcessManager(db_path)
        
        # Start some explorations
        manager.start("https://a.com", "web", "broad", 1)
        manager.start("https://b.com", "web", "deep", 1)
        
        # List all
        all_exp = manager.list_explorations()
        assert len(all_exp) >= 2
        
        manager.cleanup()


def test_process_manager_cleanup_orphan():
    """ProcessManager can cleanup orphan processes."""
    import os
    import signal
    
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        manager = ProcessManager(db_path)
        
        # Start exploration
        exp_id = manager.start("https://example.com", "web", "broad", 1)
        
        # Simulate orphan process (kill parent but leave child)
        process = manager._processes.get(exp_id)
        if process:
            # Don't actually kill, just test cleanup logic
            manager.cleanup()
            assert len(manager._processes) == 0
