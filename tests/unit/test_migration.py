"""Tests for the SchemaMigration mixin used across all SQLite-backed stores."""
import sqlite3
import tempfile
from pathlib import Path

import pytest

from src.storage.migration import SchemaMigration


class SampleStore(SchemaMigration):
    """Test store with two migrations."""

    _migrations = [
        (1, "baseline: create items table", """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL
            );
        """),
        (2, "add priority column", """
            ALTER TABLE items ADD COLUMN priority TEXT DEFAULT 'P2';
        """),
        (3, "add archived column", """
            ALTER TABLE items ADD COLUMN archived INTEGER DEFAULT 0;
        """),
    ]

    def __init__(self, db_path: str):
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._apply_migrations()


class TestSchemaMigration:
    """Tests for the SchemaMigration mixin."""

    def test_applies_all_migrations_on_fresh_db(self):
        """On a fresh database, all migrations should be applied in order."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            store = SampleStore(db_path)

            # Verify all migrations were applied
            assert store.get_schema_version() == 3

            # Verify table structure
            store._conn.execute(
                "INSERT INTO items (id, name, priority, archived) VALUES (1, 'test', 'P1', 0)"
            )
            store._conn.commit()

            row = store._conn.execute("SELECT * FROM items WHERE id = 1").fetchone()
            assert dict(row) == {"id": 1, "name": "test", "priority": "P1", "archived": 0}

            store._conn.close()
        finally:
            Path(db_path).unlink(missing_ok=True)

    def test_idempotent_second_connect(self):
        """Re-opening the database should not re-apply migrations."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            store1 = SampleStore(db_path)
            assert store1.get_schema_version() == 3
            store1._conn.close()

            # Second open — should detect existing migrations
            store2 = SampleStore(db_path)
            assert store2.get_schema_version() == 3
            store2._conn.close()
        finally:
            Path(db_path).unlink(missing_ok=True)

    def test_no_migrations_declared(self):
        """A store with no migrations should not error."""

        class EmptyStore(SchemaMigration):
            _migrations = []

            def __init__(self, db_path: str):
                self._conn = sqlite3.connect(db_path)
                self._conn.row_factory = sqlite3.Row
                self._apply_migrations()

        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            store = EmptyStore(db_path)
            assert store.get_schema_version() == 0
            store._conn.close()
        finally:
            Path(db_path).unlink(missing_ok=True)

    def test_get_migration_history(self):
        """get_migration_history should return all applied migrations."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            store = SampleStore(db_path)
            history = store.get_migration_history()
            assert len(history) == 3
            assert history[0]["version"] == 1
            assert history[0]["store_name"] == "SampleStore"
            assert "baseline" in history[0]["description"]
            assert history[1]["version"] == 2
            assert history[2]["version"] == 3
            store._conn.close()
        finally:
            Path(db_path).unlink(missing_ok=True)

    def test_migration_skips_duplicate_column(self):
        """If a column already exists (legacy migration), it should be skipped gracefully."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            # Manually create table with column already added (simulating legacy migration)
            conn = sqlite3.connect(db_path)
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS items (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL
                );
            """)
            # Simulate old migration adding the column manually
            conn.execute("ALTER TABLE items ADD COLUMN priority TEXT DEFAULT 'P2'")
            conn.commit()

            # Also create the _schema_versions table and mark v1 as done
            from src.storage.migration import MIGRATION_TABLE_SQL
            conn.executescript(MIGRATION_TABLE_SQL)
            conn.execute(
                "INSERT INTO _schema_versions (store_name, version, description, applied_at) "
                "VALUES ('SampleStore', 1, 'baseline', '2026-01-01T00:00:00')"
            )
            conn.commit()
            conn.close()

            # Now initialize SampleStore — v2 tries to add priority again, should be skipped
            store = SampleStore(db_path)

            # Should reach v3 (archived column added, priority skipped)
            assert store.get_schema_version() == 3

            # Verify archived column was added
            store._conn.execute(
                "INSERT INTO items (id, name, priority, archived) VALUES (1, 'test', 'P1', 1)"
            )
            store._conn.commit()
            row = store._conn.execute("SELECT archived FROM items WHERE id = 1").fetchone()
            assert row["archived"] == 1

            store._conn.close()
        finally:
            Path(db_path).unlink(missing_ok=True)

    def test_migration_applied_count(self):
        """_apply_migrations should return the count of newly applied migrations."""
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            db_path = f.name

        try:
            store = SampleStore(db_path)
            # First run: all 3
            assert store._apply_migrations() == 0  # Already applied

            store._conn.close()
        finally:
            Path(db_path).unlink(missing_ok=True)
