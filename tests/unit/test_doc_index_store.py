"""Unit tests for DocIndexStore — SQLite document index."""
import pytest

from src.knowledge.doc_index_store import DocIndexStore


class TestDocIndexStoreCRUD:
    """Core CRUD operations."""

    def test_insert_generates_id(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        doc_id = store.insert(
            project_name="demo",
            doc_type="markdown",
            doc_title="Test Doc",
            source_file="docs/test.md",
            char_count=1000,
        )
        assert doc_id.startswith("KDOC-")
        assert len(doc_id) >= 18  # KDOC-YYYYMMDD-NNNN
        store.close()

    def test_get_returns_record(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        doc_id = store.insert(
            project_name="demo",
            doc_type="markdown",
            doc_title="Login Requirements",
            source_file="docs/login.md",
            char_count=500,
        )
        record = store.get(doc_id)
        assert record is not None
        assert record["doc_title"] == "Login Requirements"
        assert record["project_name"] == "demo"
        assert record["chunk_count"] == 0
        store.close()

    def test_get_nonexistent(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        result = store.get("KDOC-99999999-9999")
        assert result is None
        store.close()

    def test_update_chunk_count(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        doc_id = store.insert(
            project_name="test", doc_type="pdf",
            doc_title="PDF Doc", source_file="docs/test.pdf",
        )
        store.update_chunk_count(doc_id, 5)
        record = store.get(doc_id)
        assert record["chunk_count"] == 5
        store.close()

    def test_delete(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        doc_id = store.insert(
            project_name="test", doc_type="html",
            doc_title="To Delete", source_file="docs/delete.html",
        )
        result = store.delete(doc_id)
        assert result is True
        assert store.get(doc_id) is None
        store.close()


class TestDocIndexStoreQuery:
    """Query operations."""

    def test_get_by_source(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        store.insert(
            project_name="demo", doc_type="markdown",
            doc_title="Source Test", source_file="docs/source_test.md",
        )
        record = store.get_by_source("docs/source_test.md")
        assert record is not None
        assert record["doc_title"] == "Source Test"
        store.close()

    def test_list_by_project(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        for i in range(3):
            store.insert(
                project_name="proj-a", doc_type="markdown",
                doc_title=f"Doc {i}", source_file=f"docs/doc{i}.md",
            )
        store.insert(
            project_name="proj-b", doc_type="pdf",
            doc_title="Other", source_file="docs/other.pdf",
        )
        assert len(store.list_by_project("proj-a")) == 3
        assert len(store.list_by_project("proj-b")) == 1
        store.close()

    def test_count(self, temp_db_doc):
        store = DocIndexStore(temp_db_doc)
        assert store.count() == 0
        store.insert(project_name="test", doc_type="md",
                    doc_title="D1", source_file="f1.md")
        store.insert(project_name="test", doc_type="md",
                    doc_title="D2", source_file="f2.md")
        assert store.count() == 2
        assert store.count(project_name="test") == 2
        assert store.count(project_name="other") == 0
        store.close()
