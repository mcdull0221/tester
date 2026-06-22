"""Process manager — lifecycle management for exploration subprocesses."""
from __future__ import annotations
import multiprocessing
import threading
import subprocess
import sys
import os
import signal
from src.core.explorer.explorer_status import ExplorerStatus
from src.core.explorer.explorer_process import explorer_target


class ProcessManager:
    """Manage exploration subprocess lifecycle."""

    def __init__(self, db_path: str = "data/knowledge_graph.db"):
        self._db_path = db_path
        self._status = ExplorerStatus(db_path)
        self._processes: dict[int, multiprocessing.Process] = {}
        self._queues: dict[int, multiprocessing.Queue] = {}
        
        # Cleanup orphan processes on startup
        self._cleanup_orphans()

    def start(self, target: str, platform: str, strategy: str,
              max_steps: int = 100) -> int:
        """Start exploration in subprocess.

        Returns:
            Exploration ID for tracking
        """
        # Create exploration record
        exp_id = self._status.create(target, platform, strategy)
        self._status.mark_running(exp_id)

        # Create queue for results
        result_queue = multiprocessing.Queue()
        self._queues[exp_id] = result_queue

        # Start subprocess
        process = multiprocessing.Process(
            target=explorer_target,
            args=(self._db_path, target, platform, strategy, max_steps, result_queue),
        )
        process.start()
        self._processes[exp_id] = process

        # Start result collector thread
        collector = threading.Thread(
            target=self._collect_result,
            args=(exp_id, result_queue),
            daemon=True,
        )
        collector.start()

        return exp_id

    def _collect_result(self, exp_id: int, queue: multiprocessing.Queue):
        """Collect result from subprocess."""
        try:
            result = queue.get(timeout=600)  # 10 minute timeout
            if result.get("status") == "completed":
                self._status.update(
                    exp_id,
                    status="completed",
                    step_count=result.get("steps_taken", 0),
                )
            else:
                self._status.mark_failed(exp_id, result.get("error", "Unknown error"))
        except Exception as e:
            self._status.mark_failed(exp_id, str(e))

    def get_status(self, exp_id: int) -> dict | None:
        """Get exploration status."""
        return self._status.get(exp_id)

    def list_explorations(self, status: str = None) -> list[dict]:
        """List explorations."""
        return self._status.list_by_status(status)

    def stop(self, exp_id: int):
        """Stop exploration subprocess."""
        process = self._processes.get(exp_id)
        if process and process.is_alive():
            process.terminate()
            process.join(timeout=5)
            self._status.mark_failed(exp_id, "Stopped by user")

    def cleanup(self):
        """Cleanup all processes and connections."""
        for exp_id, process in self._processes.items():
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
        self._processes.clear()
        self._queues.clear()
        self._status.close()

    def _cleanup_orphans(self):
        """Cleanup orphan processes from previous runs."""
        try:
            # Find python processes with explorer_target in command line
            if sys.platform == 'win32':
                result = subprocess.run(
                    ['wmic', 'process', 'where', 
                     "CommandLine like '%explorer_target%' and Name='python.exe'",
                     'get', 'ProcessId'],
                    capture_output=True, text=True, timeout=5
                )
                for line in result.stdout.split('\n'):
                    line = line.strip()
                    if line.isdigit():
                        pid = int(line)
                        try:
                            os.kill(pid, signal.SIGTERM)
                        except (ProcessLookupError, PermissionError):
                            pass
        except Exception:
            pass  # Ignore cleanup errors
