"""Tests for BatchExplorer."""
import pytest
from src.explorers.batch_explorer import BatchExplorer


class TestBatchExplorer:
    def test_initialization(self):
        explorer = BatchExplorer()
        assert explorer is not None

    def test_build_url_list(self):
        explorer = BatchExplorer()
        urls = explorer.build_url_list(
            base_url="https://app.example.com",
            modules=["设备中心", "订单中心"]
        )
        assert len(urls) == 2
        assert urls[0].startswith("https://app.example.com/#/")

    def test_merge_results(self):
        explorer = BatchExplorer()
        results = [
            {"module": "A", "pages": 5, "scenarios": 3, "status": "success"},
            {"module": "B", "pages": 3, "scenarios": 2, "status": "success"},
        ]
        merged = explorer.merge_results(results)
        assert merged["total_pages"] == 8
        assert merged["total_scenarios"] == 5
        assert merged["successful"] == 2
