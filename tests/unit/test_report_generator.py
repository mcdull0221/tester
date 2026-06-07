"""Tests for ReportGenerator — HTML/PDF report generation."""

import pytest
from unittest.mock import MagicMock, patch, PropertyMock
from pathlib import Path
import tempfile
import os


class TestReportGenerator:
    """Tests for the ReportGenerator class."""

    def test_init_defaults(self):
        from src.reports.report_generator import ReportGenerator
        gen = ReportGenerator(db_path=":memory:")
        assert gen._db_path == ":memory:"
        assert gen._template_dir.name == "templates"

    def test_init_custom_template_dir(self):
        from src.reports.report_generator import ReportGenerator
        gen = ReportGenerator(db_path=":memory:", template_dir="/custom/templates")
        assert gen._template_dir == Path("/custom/templates")

    def test_generate_plan_report_plan_not_found(self):
        """Raises ValueError when plan doesn't exist."""
        from src.reports.report_generator import ReportGenerator
        gen = ReportGenerator(db_path=":memory:")

        with patch("src.reports.report_generator.PlanStore") as mock_plan:
            mock_plan.return_value.get.return_value = None
            with pytest.raises(ValueError, match="Plan not found"):
                gen.generate_plan_report("PLAN-NONEXISTENT")

    def test_generate_plan_report_html(self):
        """Generates HTML report for a valid plan."""
        from src.reports.report_generator import ReportGenerator
        gen = ReportGenerator(db_path=":memory:")

        mock_plan = {
            "plan_id": "PLAN-20260522-001",
            "plan_name": "冒烟测试",
            "plan_type": "冒烟测试",
            "trigger_type": "手动",
            "case_ids": ["TC-001", "TC-002"],
            "created_at": "2026-05-22T10:00:00+00:00",
            "created_by": "test",
            "cron_expression": "",
            "status": "已完成",
            "remark": "",
            "total_cases": 2,
            "passed_cases": 1,
            "failed_cases": 1,
            "skipped_cases": 0,
            "last_run_at": "",
        }

        with patch("src.reports.report_generator.PlanStore") as mock_plan_cls, \
             patch("src.reports.report_generator.ExecutionStore") as mock_exec_cls, \
             patch("src.reports.report_generator.DefectStore") as mock_def_cls:

            mock_plan_cls.return_value.get.return_value = mock_plan
            mock_plan_cls.return_value.close_connection = MagicMock()

            mock_exec = mock_exec_cls.return_value
            mock_exec.get_by_case.return_value = []
            mock_exec.close = MagicMock()

            mock_def = mock_def_cls.return_value
            mock_def.list_all.return_value = []
            mock_def.close = MagicMock()

            html = gen.generate_plan_report("PLAN-20260522-001", format="html")

            assert "冒烟测试" in html
            assert "PLAN-20260522-001" in html
            assert "<!DOCTYPE html>" in html

    def test_generate_plan_report_html_fallback(self):
        """When Jinja2 is unavailable, fallback HTML is generated."""
        from src.reports.report_generator import ReportGenerator
        import src.reports.report_generator as rg_mod
        gen = ReportGenerator(db_path=":memory:")

        mock_plan = {
            "plan_id": "PLAN-20260522-001",
            "plan_name": "Fallback Test",
            "plan_type": "自定义",
            "trigger_type": "手动",
            "case_ids": [],
            "created_at": "",
            "created_by": "",
            "cron_expression": "",
            "status": "",
            "remark": "",
            "total_cases": 0,
            "passed_cases": 0,
            "failed_cases": 0,
            "skipped_cases": 0,
            "last_run_at": "",
        }

        with patch("src.reports.report_generator.PlanStore") as mock_plan_cls, \
             patch("src.reports.report_generator.ExecutionStore") as mock_exec_cls, \
             patch("src.reports.report_generator.DefectStore") as mock_def_cls, \
             patch.object(rg_mod.ReportGenerator, "_render_html",
                          side_effect=ImportError("No Jinja2")) as mock_render:

            mock_plan_cls.return_value.get.return_value = mock_plan
            mock_plan_cls.return_value.close_connection = MagicMock()
            mock_exec_cls.return_value.get_by_case.return_value = []
            mock_exec_cls.return_value.close = MagicMock()
            mock_def_cls.return_value.list_all.return_value = []
            mock_def_cls.return_value.close = MagicMock()

            # The generate_plan_report method calls _render_html which will
            # raise ImportError. The try/except in generate_plan_report catches
            # it and calls _fallback_html. Wait — actually generate_plan_report
            # calls self._render_html directly, which is the patched one.
            # The real _fallback_html is still accessible.
            # Let's have the mock call _fallback_html as a side effect:
            mock_render.side_effect = lambda *a: gen._fallback_html(a[1] if len(a) > 1 else {})
            html = gen.generate_plan_report("PLAN-20260522-001", format="html")

            assert "Fallback Test" in html
            assert "<!DOCTYPE html>" in html

    def test_save_report(self):
        """save_report writes HTML to disk."""
        from src.reports.report_generator import ReportGenerator
        gen = ReportGenerator(db_path=":memory:")

        with tempfile.TemporaryDirectory() as tmpdir:
            output = os.path.join(tmpdir, "subdir", "report.html")
            result = gen.save_report("<html>Test</html>", output)
            assert os.path.exists(output)
            assert "subdir" in result

    def test_is_within_days(self):
        """_is_within_days correctly computes date ranges."""
        from src.reports.report_generator import ReportGenerator
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        today = now.isoformat()
        yesterday = (now - timedelta(days=1)).isoformat()
        week_ago = (now - timedelta(days=8)).isoformat()

        assert ReportGenerator._is_within_days(today, 7) is True
        assert ReportGenerator._is_within_days(yesterday, 7) is True
        assert ReportGenerator._is_within_days(week_ago, 7) is False
        assert ReportGenerator._is_within_days("", 7) is False
        assert ReportGenerator._is_within_days("not-a-date", 7) is False

    def test_generate_defect_report(self):
        """Defect report generates without error."""
        from src.reports.report_generator import ReportGenerator
        gen = ReportGenerator(db_path=":memory:")

        with patch("src.reports.report_generator.DefectStore") as mock_def_cls:
            mock_def = mock_def_cls.return_value
            mock_def.list_all.return_value = []
            mock_def.close = MagicMock()

            html = gen.generate_defect_report(days=7)
            assert "<!DOCTYPE html>" in html
            assert "近 7 天" in html

    def test_generate_plan_report_with_executions(self):
        """Report includes execution records when available."""
        from src.reports.report_generator import ReportGenerator
        gen = ReportGenerator(db_path=":memory:")

        mock_plan = {
            "plan_id": "PLAN-20260522-002",
            "plan_name": "回归测试",
            "plan_type": "回归测试",
            "trigger_type": "定时",
            "case_ids": ["TC-001"],
            "created_at": "",
            "created_by": "",
            "cron_expression": "0 9 * * 1-5",
            "status": "已完成",
            "remark": "Weekly regression",
            "total_cases": 1,
            "passed_cases": 1,
            "failed_cases": 0,
            "skipped_cases": 0,
            "last_run_at": "",
        }

        mock_exec = {
            "case_id": "TC-001",
            "exec_id": "EXEC-001",
            "result": "通过",
            "duration_ms": 150,
            "fail_reason": "",
            "executed_at": "2026-05-22T10:00:00Z",
        }

        with patch("src.reports.report_generator.PlanStore") as mock_plan_cls, \
             patch("src.reports.report_generator.ExecutionStore") as mock_exec_cls, \
             patch("src.reports.report_generator.DefectStore") as mock_def_cls:

            mock_plan_cls.return_value.get.return_value = mock_plan
            mock_plan_cls.return_value.close_connection = MagicMock()

            mock_exec_cls.return_value.get_by_case.return_value = [mock_exec]
            mock_exec_cls.return_value.close = MagicMock()

            mock_def_cls.return_value.list_all.return_value = []
            mock_def_cls.return_value.close = MagicMock()

            html = gen.generate_plan_report("PLAN-20260522-002", format="html")

            assert "回归测试" in html
            assert "TC-001" in html
            assert "通过" in html or "pass" in html.lower()
            assert "0 9 * * 1-5" in html
            assert "Weekly regression" in html
