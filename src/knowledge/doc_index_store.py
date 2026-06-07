"""Document index store — SQLite table tracking documents imported into the knowledge base."""
from __future__ import annotations
from pathlib import Path
import sqlite3
from datetime import datetime, timezone
from typing import Optional

from src.storage.migration import SchemaMigration


class DocIndexStore(SchemaMigration):
    """SQLite-backed store tracking which documents have been imported into the KB.

    Follows the same pattern as CaseStore/ExecutionStore/DefectStore:
    - executescript() DDL
    - sqlite3.Row factory
    - date-bucketed ID generation
    - close() cleanup
    """

    _migrations = [
        (1, "baseline: knowledge_docs table", ""),
    ]

    def __init__(self, db_path: str = "data/doc_index.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._create_table()
        self._apply_migrations()

    def _create_table(self) -> None:
        self._conn.executescript("""
            CREATE TABLE IF NOT EXISTS knowledge_docs (
                doc_id         TEXT PRIMARY KEY,
                project_name   TEXT NOT NULL DEFAULT '',
                doc_type       TEXT NOT NULL DEFAULT '',
                doc_title      TEXT NOT NULL DEFAULT '',
                source_file    TEXT NOT NULL DEFAULT '',
                chunk_count    INTEGER NOT NULL DEFAULT 0,
                char_count     INTEGER NOT NULL DEFAULT 0,
                imported_by    TEXT NOT NULL DEFAULT 'cli',
                imported_at    TEXT NOT NULL DEFAULT '',
                updated_at     TEXT NOT NULL DEFAULT '',
                metadata_json  TEXT NOT NULL DEFAULT '{}'
            );
            CREATE INDEX IF NOT EXISTS idx_kd_project ON knowledge_docs(project_name);
            CREATE INDEX IF NOT EXISTS idx_kd_type    ON knowledge_docs(doc_type);
            CREATE INDEX IF NOT EXISTS idx_kd_imported ON knowledge_docs(imported_at);
        """)

    def insert(self, project_name: str, doc_type: str, doc_title: str,
               source_file: str, char_count: int = 0,
               metadata: Optional[dict] = None) -> str:
        """Insert a document record. Returns doc_id."""
        import json
        doc_id = self._generate_id()
        now = datetime.now(timezone.utc).isoformat()

        self._conn.execute("""
            INSERT INTO knowledge_docs (doc_id, project_name, doc_type, doc_title,
                source_file, char_count, imported_at, updated_at, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            doc_id, project_name, doc_type, doc_title,
            source_file, char_count, now, now,
            json.dumps(metadata or {}, ensure_ascii=False),
        ))
        self._conn.commit()
        return doc_id

    def update_chunk_count(self, doc_id: str, chunk_count: int) -> None:
        """Update the chunk count for a document."""
        now = datetime.now(timezone.utc).isoformat()
        self._conn.execute(
            "UPDATE knowledge_docs SET chunk_count = ?, updated_at = ? WHERE doc_id = ?",
            (chunk_count, now, doc_id),
        )
        self._conn.commit()

    def get(self, doc_id: str) -> Optional[dict]:
        """Get a document record by ID."""
        row = self._conn.execute(
            "SELECT * FROM knowledge_docs WHERE doc_id = ?", (doc_id,)
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        import json
        d['metadata'] = json.loads(d.pop('metadata_json', '{}'))
        return d

    def get_by_source(self, source_file: str) -> Optional[dict]:
        """Find a document by its source file path."""
        row = self._conn.execute(
            "SELECT * FROM knowledge_docs WHERE source_file = ?", (source_file,)
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        import json
        d['metadata'] = json.loads(d.pop('metadata_json', '{}'))
        return d

    def list_by_project(self, project_name: str) -> list[dict]:
        """List all documents for a project."""
        rows = self._conn.execute(
            "SELECT * FROM knowledge_docs WHERE project_name = ? ORDER BY imported_at DESC",
            (project_name,)
        ).fetchall()
        import json
        results = []
        for row in rows:
            d = dict(row)
            d['metadata'] = json.loads(d.pop('metadata_json', '{}'))
            results.append(d)
        return results

    def count(self, project_name: Optional[str] = None) -> int:
        """Count documents, optionally filtered by project."""
        if project_name:
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM knowledge_docs WHERE project_name = ?",
                (project_name,),
            ).fetchone()
        else:
            row = self._conn.execute("SELECT COUNT(*) as cnt FROM knowledge_docs").fetchone()
        return row["cnt"] if row else 0

    def delete(self, doc_id: str) -> bool:
        """Delete a document record. Returns True if deleted."""
        cur = self._conn.execute("DELETE FROM knowledge_docs WHERE doc_id = ?", (doc_id,))
        self._conn.commit()
        return cur.rowcount > 0

    def _generate_id(self) -> str:
        """Generate a unique doc ID: KDOC-YYYYMMDD-NNNN.

        Uses BEGIN IMMEDIATE transaction to prevent races under concurrency.
        """
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        with self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            row = self._conn.execute(
                "SELECT COUNT(*) as cnt FROM knowledge_docs WHERE doc_id LIKE ?",
                (f"KDOC-{today}-%",),
            ).fetchone()
            seq = (row["cnt"] if row else 0) + 1
        return f"KDOC-{today}-{seq:04d}"

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
