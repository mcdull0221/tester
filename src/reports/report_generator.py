"""Test report generation — HTML and optional PDF output.

Generates execution reports from PlanStore + ExecutionStore data
using Jinja2 templates. Supports html (default) and pdf (via WeasyPrint) formats.

Usage:
    gen = ReportGenerator(db_path="data/platform.db")
    html = gen.generate_plan_report(plan_id="PLAN-xxx", format="html")
    gen.save_report(html, "reports/plan_report.html")
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from loguru import logger

from src.storage.plan_store import PlanStore
from src.storage.execution_store import ExecutionStore
from src.storage.defect_store import DefectStore


_TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"


class ReportGenerator:
    """Generate HTML/PDF test execution reports using Jinja2 templates.

    Args:
        db_path: Path to the SQLite platform database.
        template_dir: Override default template directory.
    """

    def __init__(
        self,
        db_path: str = "data/platform.db",
        template_dir: Optional[str] = None,
    ):
        self._db_path = db_path
        self._template_dir = Path(template_dir) if template_dir else _TEMPLATE_DIR

    def generate_plan_report(
        self,
        plan_id: str,
        format: str = "html",
    ) -> str:
        """Generate an execution report for a test plan.

        Args:
            plan_id: The plan ID to report on.
            format: Output format — "html" (default) or "pdf".

        Returns:
            The rendered report as a string (HTML) or bytes path (PDF).
        """
        plan_store = PlanStore(self._db_path)
        exec_store = ExecutionStore(self._db_path)
        defect_store = DefectStore(self._db_path)

        try:
            plan = plan_store.get(plan_id)
            if not plan:
                raise ValueError(f"Plan not found: {plan_id}")

            # Gather execution records for this plan
            executions = self._get_plan_executions(
                exec_store, plan.get("case_ids", []), plan_id
            )

            # Gather defects linked to plan executions
            defects = self._get_plan_defects(defect_store, [e["exec_id"] for e in executions])

            # Compute summary
            results = [e.get("exec_result", "") for e in executions]
            passed = results.count("通过")
            failed = results.count("失败") + results.count("错误")
            skipped = results.count("跳过")

            context = {
                "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "plan": plan,
                "executions": executions,
                "defects": defects,
                "summary": {
                    "total": len(executions),
                    "passed": passed,
                    "failed": failed,
                    "skipped": skipped,
                    "pass_rate": round(passed / max(len(executions), 1) * 100, 1),
                    "duration_ms": sum(e.get("exec_duration_ms", 0) for e in executions),
                },
            }

            if format == "pdf":
                return self._render_pdf("plan_report.html.j2", context)
            return self._render_html("plan_report.html.j2", context)

        finally:
            plan_store.close_connection()
            exec_store.close()
            defect_store.close()

    def generate_defect_report(self, days: int = 7) -> str:
        """Generate a defect summary report for recent activity.

        Args:
            days: Number of days to look back.

        Returns:
            HTML string of the defect report.
        """
        defect_store = DefectStore(self._db_path)

        try:
            defects = defect_store.list_all(limit=200)
            recent = [
                d for d in defects
                if self._is_within_days(d.get("created_at", ""), days)
            ]

            by_severity = {"严重": 0, "一般": 0, "轻微": 0}
            by_status = {}
            for d in recent:
                sev = d.get("severity", "一般")
                by_severity[sev] = by_severity.get(sev, 0) + 1
                st = d.get("status", "未处理")
                by_status[st] = by_status.get(st, 0) + 1

            context = {
                "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "days": days,
                "defects": recent,
                "total": len(recent),
                "by_severity": by_severity,
                "by_status": by_status,
            }

            return self._render_html("defect_report.html.j2", context)

        finally:
            defect_store.close()

    def save_report(self, content: str, output_path: str) -> str:
        """Save a rendered report to disk.

        Args:
            content: The rendered report string.
            output_path: Destination file path.

        Returns:
            The absolute path to the saved file.
        """
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(content, encoding="utf-8")
        logger.info(f"Report saved: {out}")
        return str(out.resolve())

    # ── Internal ──────────────────────────────────────────────

    def _get_plan_executions(
        self, exec_store: ExecutionStore, case_ids: list[str], plan_id: str
    ) -> list[dict]:
        """Collect execution records linked to the plan's cases."""
        executions = []
        for cid in case_ids:
            recs = exec_store.get_by_case(cid, limit=5)
            for r in recs:
                r_dict = dict(r) if hasattr(r, "keys") else vars(r)
                executions.append(r_dict)
        return executions

    def _get_plan_defects(
        self, defect_store: DefectStore, exec_ids: list[str]
    ) -> list[dict]:
        """Collect defects linked to the plan's executions."""
        all_defects = defect_store.list_all(limit=500)
        exec_id_set = set(exec_ids)
        return [d for d in all_defects if d.get("exec_id", "") in exec_id_set]

    def _render_html(self, template_name: str, context: dict) -> str:
        """Render a Jinja2 template to HTML."""
        try:
            from jinja2 import Environment, FileSystemLoader

            env = Environment(
                loader=FileSystemLoader(str(self._template_dir)),
                autoescape=True,
            )
            template = env.get_template(template_name)
            return template.render(**context)
        except ImportError:
            logger.error("Jinja2 not installed. Install with: pip install jinja2")
            return self._fallback_html(context)
        except Exception as e:
            logger.error(f"Template rendering failed: {e}")
            return self._fallback_html(context)

    def _render_pdf(self, template_name: str, context: dict) -> str:
        """Render to PDF via WeasyPrint. Returns path to the PDF file."""
        html = self._render_html(template_name, context)

        try:
            from weasyprint import HTML

            plan_id = context.get("plan", {}).get("plan_id", "report")
            output_path = str(
                Path(self._db_path).parent / "reports" / f"{plan_id}_report.pdf"
            )
            Path(output_path).parent.mkdir(parents=True, exist_ok=True)
            HTML(string=html).write_pdf(output_path)
            logger.info(f"PDF report saved: {output_path}")
            return output_path
        except ImportError:
            logger.warning("WeasyPrint not available — saving as HTML fallback")
            fallback = str(
                Path(self._db_path).parent / "reports" / f"{context.get('plan', {}).get('plan_id', 'report')}_report.html"
            )
            self.save_report(html, fallback)
            return fallback
        except Exception as e:
            logger.error(f"PDF generation failed: {e}")
            return f"Error: {e}"

    def _fallback_html(self, context: dict) -> str:
        """Minimal HTML fallback when Jinja2 is unavailable."""
        plan = context.get("plan", {})
        summary = context.get("summary", {})
        lines = [
            "<!DOCTYPE html><html><head><meta charset='utf-8'>",
            f"<title>测试报告 - {plan.get('plan_name', 'Unknown')}</title>",
            "<style>body{font-family:sans-serif;margin:2em;}"
            "table{border-collapse:collapse;width:100%}"
            "th,td{border:1px solid #ddd;padding:8px;text-align:left}"
            "th{background:#4a90d9;color:white}"
            ".pass{color:green}.fail{color:red}</style></head><body>",
            f"<h1>测试报告: {plan.get('plan_name', 'Unknown')}</h1>",
            f"<p>计划编号: {plan.get('plan_id', '-')}</p>",
            f"<p>生成时间: {context.get('generated_at', '-')}</p>",
            "<h2>执行概要</h2>",
            f"<p>总计: {summary.get('total', 0)} | "
            f"通过: {summary.get('passed', 0)} | "
            f"失败: {summary.get('failed', 0)} | "
            f"跳过: {summary.get('skipped', 0)} | "
            f"通过率: {summary.get('pass_rate', 0)}%</p>",
            "</body></html>",
        ]
        return "\n".join(lines)

    @staticmethod
    def _is_within_days(date_str: str, days: int) -> bool:
        """Check if an ISO date string is within N days from now."""
        if not date_str:
            return False
        try:
            dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            delta = datetime.now(timezone.utc) - dt.replace(tzinfo=timezone.utc)
            return delta.days < days
        except (ValueError, TypeError):
            return False
