"""Explorer process — runs exploration in subprocess."""
from __future__ import annotations
import multiprocessing
from dataclasses import dataclass


def explorer_target(db_path: str, target: str, platform: str,
                    strategy: str, max_steps: int, result_queue: multiprocessing.Queue):
    """Target function for subprocess execution."""
    status = None
    exp_id = None
    try:
        from src.core.explorer.explorer_status import ExplorerStatus
        from src.core.explorer.explorer_agent import ExplorerAgent, StopConditions
        from src.adapters.web_adapter import WebAdapter

        status = ExplorerStatus(db_path)
        agent = ExplorerAgent(db_path)

        if platform == "web":
            adapter = WebAdapter()
        else:
            raise ValueError(f"Unsupported platform: {platform}")

        agent._stop = StopConditions(max_steps=max_steps)

        exp_id = status.create(target, platform, strategy)
        status.mark_running(exp_id)

        agent.connect(adapter, target)
        results = agent.explore(target, strategy=strategy, platform=platform)

        status.update(
            exp_id,
            status="completed",
            step_count=results["steps_taken"],
            pages_explored=len(results.get("pages_explored", [])),
            cases_generated=len(results.get("cases_generated", [])),
            gaps_found=len(results.get("gaps_found", [])),
        )

        result_queue.put({
            "exp_id": exp_id,
            "status": "completed",
            **results,
        })

    except Exception as e:
        import traceback
        error_msg = f"{e}\n{traceback.format_exc()}"

        if status and exp_id is not None:
            status.mark_failed(exp_id, error_msg)

        result_queue.put({
            "status": "failed",
            "steps_taken": 0,
            "error": error_msg,
        })


@dataclass
class ExplorerProcess:
    """Wrapper for running exploration in subprocess."""

    db_path: str

    def run_sync(self, target: str, platform: str, strategy: str,
                 max_steps: int = 100) -> dict:
        """Run exploration synchronously (for testing).

        In production, use start() + wait() for async execution.
        """
        result_queue = multiprocessing.Queue()

        process = multiprocessing.Process(
            target=explorer_target,
            args=(self.db_path, target, platform, strategy, max_steps, result_queue),
        )
        process.start()
        process.join(timeout=300)

        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
            return {"status": "timeout", "error": "Exploration timed out"}

        if not result_queue.empty():
            return result_queue.get_nowait()

        return {"status": "failed", "error": "No result returned"}

    def start(self, target: str, platform: str, strategy: str,
              max_steps: int = 100) -> multiprocessing.Process:
        """Start exploration in background subprocess."""
        result_queue = multiprocessing.Queue()

        process = multiprocessing.Process(
            target=explorer_target,
            args=(self.db_path, target, platform, strategy, max_steps, result_queue),
        )
        process.start()

        return process
