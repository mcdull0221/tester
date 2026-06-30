"""Tests for ExplorationStore — exploration report CRUD."""
import pytest
import tempfile
import os
from pathlib import Path

@pytest.fixture
def temp_db():
    """Create a temporary database for testing."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test.db")
        yield db_path

@pytest.fixture
def store(temp_db):
    """Create ExplorationStore with temp database."""
    from src.storage.exploration_store import ExplorationStore
    s = ExplorationStore(db_path=temp_db)
    yield s
    s.close()


class TestExplorationStore:
    """Test exploration report storage operations."""

    def test_insert_and_get(self, store):
        """Insert an exploration report and retrieve it."""
        report_id = store.insert(
            module_name="设备中心",
            url="https://example.com/device",
            page_graph='{"pages": ["主页", "新增弹窗"]}',
            test_points='[{"id": "TP-1", "description": "新增设备"}]',
            suggested_cases='[{"test_item": "新增设备成功"}]',
            pokb_updates='[{"element": "提交按钮"}]'
        )
        assert report_id is not None
        assert report_id > 0

        report = store.get(report_id)
        assert report is not None
        assert report["module_name"] == "设备中心"
        assert report["url"] == "https://example.com/device"

    def test_list_recent(self, store):
        """List recent exploration reports."""
        store.insert(module_name="模块A", url="http://a.com")
        store.insert(module_name="模块B", url="http://b.com")

        reports = store.list_recent(limit=10)
        assert len(reports) == 2
        assert reports[0]["module_name"] == "模块B"  # newest first

    def test_delete(self, store):
        """Delete an exploration report."""
        report_id = store.insert(module_name="测试", url="http://test.com")
        store.delete(report_id)
        assert store.get(report_id) is None

    def test_count(self, store):
        """Count total exploration reports."""
        assert store.count() == 0
        store.insert(module_name="A", url="http://a.com")
        store.insert(module_name="B", url="http://b.com")
        assert store.count() == 2

    def test_count_pages(self, store):
        """Count unique explored pages by URL."""
        store.insert(module_name="A", url="http://a.com/page1")
        store.insert(module_name="B", url="http://a.com/page1")
        store.insert(module_name="C", url="http://a.com/page2")
        assert store.count_pages() == 2

    def test_get_platform_distribution(self, store):
        """Get platform distribution from explored URLs."""
        store.insert(module_name="A", url="https://app.example.com/page1")
        store.insert(module_name="B", url="https://app.example.com/page2")
        store.insert(module_name="C", url="https://www.taobao.com/item")
        dist = store.get_platform_distribution()
        assert dist["示例平台"] == 2
        assert dist["淘宝"] == 1
