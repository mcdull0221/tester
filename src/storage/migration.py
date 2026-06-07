"""Lightweight schema migration mixin for SQLite-backed stores.

Each Store can declare `_migrations: list[tuple[int, str, str]]` where each
tuple is (version, description, sql). On init, the mixin applies any pending
migrations in order.

Unlike Alembic, this is deliberately minimal — 7 tables × ~15 DDL operations
over a project lifetime doesn't justify a heavyweight migration tool.
"""

import sqlite3
from datetime import datetime, timezone

from loguru import logger


MIGRATION_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS _schema_versions (
    store_name  TEXT NOT NULL,
    version     INTEGER NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    applied_at  TEXT NOT NULL,
    PRIMARY KEY (store_name, version)
);
"""


class SchemaMigration:
    """Mixin that adds ordered, idempotent schema migration to any Store.

    Usage in a Store class::

        class MyStore(SchemaMigration):
            _migrations = [
                (1, "add priority column", "ALTER TABLE items ADD COLUMN priority TEXT DEFAULT 'P2';"),
                (2, "add tags index", "CREATE INDEX IF NOT EXISTS idx_tags ON items(tags);"),
            ]

            def __init__(self, db_path="data/db.sqlite"):
                self._conn = sqlite3.connect(db_path)
                self._conn.row_factory = sqlite3.Row
                self._apply_migrations()  # <-- call in __init__
    """

    _migrations: list[tuple[int, str, str]] = []

    # ── Public API ──────────────────────────────────────────

    def _apply_migrations(self) -> int:
        """Apply any pending schema migrations.

        Returns:
            Number of migrations applied.
        """
        store_name = type(self).__name__
        if not self._migrations:
            logger.debug(f"[{store_name}] No migrations declared")
            return 0

        # Ensure migration tracking table exists
        self._conn.executescript(MIGRATION_TABLE_SQL)

        # Get current version (0 = no migrations applied yet)
        row = self._conn.execute(
            "SELECT MAX(version) as v FROM _schema_versions WHERE store_name = ?",
            (store_name,),
        ).fetchone()
        current = row["v"] if row and row["v"] is not None else 0

        # Apply pending migrations in version order
        applied = 0
        for version, description, sql in sorted(self._migrations, key=lambda m: m[0]):
            if version > current:
                if sql:  # Empty SQL = baseline marker only
                    try:
                        self._conn.executescript(sql)
                    except sqlite3.OperationalError as e:
                        # Column/table may already exist from a legacy migration.
                        # This is safe because our CREATE TABLE uses IF NOT EXISTS
                        # and ALTER TABLE ADD COLUMN is harmless to retry.
                        err_msg = str(e).lower()
                        if "duplicate column" in err_msg or "already exists" in err_msg:
                            logger.debug(
                                f"[{store_name}] Migration v{version} skipped "
                                f"(already applied by legacy mechanism): {description}"
                            )
                        else:
                            raise
                self._conn.execute(
                    "INSERT INTO _schema_versions "
                    "(store_name, version, description, applied_at) "
                    "VALUES (?, ?, ?, ?)",
                    (
                        store_name,
                        version,
                        description,
                        datetime.now(timezone.utc).isoformat(),
                    ),
                )
                self._conn.commit()
                logger.info(
                    f"[{store_name}] Migration v{version} applied: {description}"
                )
                applied += 1

        if applied == 0:
            logger.debug(f"[{store_name}] Schema up-to-date (v{current})")

        return applied

    def get_schema_version(self) -> int:
        """Return the highest applied migration version for this store."""
        store_name = type(self).__name__
        try:
            row = self._conn.execute(
                "SELECT MAX(version) as v FROM _schema_versions WHERE store_name = ?",
                (store_name,),
            ).fetchone()
        except sqlite3.OperationalError:
            return 0
        return row["v"] if row and row["v"] is not None else 0

    def get_migration_history(self) -> list[dict]:
        """Return all applied migrations for this store."""
        store_name = type(self).__name__
        try:
            rows = self._conn.execute(
                "SELECT * FROM _schema_versions WHERE store_name = ? ORDER BY version",
                (store_name,),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
        return [dict(r) for r in rows]
