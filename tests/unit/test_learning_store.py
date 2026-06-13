"""Tests for LearningStore — learning records."""
import pytest
import tempfile
import os

@pytest.fixture
def temp_db():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        yield db_path

@pytest.fixture
def store(temp_db):
    from src.storage.learning_store import LearningStore
    s = LearningStore(db_path=temp_db)
    yield s
    s.close()


class TestLearningStore:
    """Test learning record storage."""

    def test_insert_learning_record(self, store):
        """Insert a learning record."""
        record_id = store.insert(
            exec_id="EXEC-001",
            update_type="pokb",
            update_detail='{"action": "add", "element": "提交按钮"}'
        )
        assert record_id is not None

    def test_list_by_type(self, store):
        """List learning records by type."""
        store.insert(exec_id="EXEC-001", update_type="pokb", update_detail="{}")
        store.insert(exec_id="EXEC-001", update_type="knowledge", update_detail="{}")

        pokb_records = store.list_by_type("pokb")
        assert len(pokb_records) == 1
