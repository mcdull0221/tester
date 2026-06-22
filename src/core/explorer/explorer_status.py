"""Explorer status management — SQLite-based state tracking."""
from __future__ import annotations
from datetime import datetime


class ExplorerStatus:
    """Manage exploration status via SQLite."""
    
    def __init__(self, db_path: str = "data/knowledge_graph.db"):
        from src.storage.knowledge_graph_store import KnowledgeGraphStore
        self._store = KnowledgeGraphStore(db_path)
    
    def create(self, target: str, platform: str, strategy: str) -> int:
        """Create new exploration record."""
        return self._store.create_exploration(target, platform, strategy)
    
    def update(self, exp_id: int, **kwargs):
        """Update exploration metrics."""
        self._store.update_exploration_status(exp_id, **kwargs)
    
    def get(self, exp_id: int) -> dict | None:
        """Get exploration status."""
        return self._store.get_exploration(exp_id)
    
    def mark_running(self, exp_id: int):
        """Mark exploration as running."""
        self._store.update_exploration_status(exp_id, status="running")
    
    def mark_completed(self, exp_id: int):
        """Mark exploration as completed."""
        self._store.update_exploration_status(exp_id, status="completed")
    
    def mark_failed(self, exp_id: int, error: str):
        """Mark exploration as failed."""
        self._store.update_exploration_status(
            exp_id, status="failed", error_message=error
        )
    
    def list_by_status(self, status: str = None) -> list[dict]:
        """List explorations by status."""
        return self._store.list_explorations(status)
    
    def close(self):
        """Close database connection."""
        self._store.close()
