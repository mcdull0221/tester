"""Test exploration status management."""
import tempfile
import os
from src.storage.knowledge_graph_store import KnowledgeGraphStore


def test_exploration_status_table():
    """explorations table exists and supports status tracking."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        store = KnowledgeGraphStore(db_path)
        try:
            # Create exploration
            exp_id = store.create_exploration(
                target="https://example.com",
                platform="web",
                strategy="broad",
            )
            assert exp_id > 0

            # Update status
            store.update_exploration_status(
                exp_id=exp_id,
                status="running",
                step_count=10,
            )

            # Query
            exp = store.get_exploration(exp_id)
            assert exp["status"] == "running"
            assert exp["step_count"] == 10
        finally:
            store.close()


def test_exploration_status_transitions():
    """Status transitions: pending -> running -> completed/failed."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        store = KnowledgeGraphStore(db_path)
        try:
            exp_id = store.create_exploration(
                target="https://example.com",
                platform="web",
                strategy="broad",
            )

            # pending -> running
            store.update_exploration_status(exp_id, status="running")
            exp = store.get_exploration(exp_id)
            assert exp["status"] == "running"

            # running -> completed
            store.update_exploration_status(exp_id, status="completed")
            exp = store.get_exploration(exp_id)
            assert exp["status"] == "completed"
        finally:
            store.close()
