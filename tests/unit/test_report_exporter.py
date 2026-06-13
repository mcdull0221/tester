"""Tests for ReportExporter."""
import pytest
import tempfile
import os
from src.explorers.report_exporter import ReportExporter


class TestReportExporter:
    def test_initialization(self):
        exporter = ReportExporter()
        assert exporter is not None

    def test_export_json(self):
        exporter = ReportExporter()
        data = {"pages": 5, "scenarios": 3}
        with tempfile.TemporaryDirectory() as tmpdir:
            path = os.path.join(tmpdir, "report.json")
            result = exporter.export_json(data, path)
            assert result is True
            assert os.path.exists(path)

    def test_generate_summary(self):
        exporter = ReportExporter()
        results = [
            {"module": "A", "pages": 5, "scenarios": 3, "passed": 2},
            {"module": "B", "pages": 3, "scenarios": 2, "passed": 2},
        ]
        summary = exporter.generate_summary(results)
        assert summary["total_pages"] == 8
        assert summary["total_passed"] == 4
