"""Report Exporter — export exploration results."""
from __future__ import annotations
import json
from loguru import logger


class ReportExporter:
    """Export exploration results to various formats."""

    def export_json(self, data: dict, path: str) -> bool:
        """Export data to JSON file."""
        try:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"[ReportExporter] Exported to {path}")
            return True
        except Exception as e:
            logger.error(f"[ReportExporter] Export failed: {e}")
            return False

    def generate_summary(self, results: list[dict]) -> dict:
        """Generate summary from batch results."""
        total_pages = sum(r.get("pages", 0) for r in results)
        total_scenarios = sum(r.get("scenarios", 0) for r in results)
        total_passed = sum(r.get("passed", 0) for r in results)
        total_failed = sum(r.get("failed", 0) for r in results)
        return {
            "total_modules": len(results),
            "total_pages": total_pages,
            "total_scenarios": total_scenarios,
            "total_passed": total_passed,
            "total_failed": total_failed,
            "pass_rate": total_passed / (total_passed + total_failed) if (total_passed + total_failed) > 0 else 0,
        }

    def export_html(self, data: dict, path: str) -> bool:
        """Export data to HTML report."""
        try:
            html = self._generate_html(data)
            with open(path, 'w', encoding='utf-8') as f:
                f.write(html)
            logger.info(f"[ReportExporter] HTML exported to {path}")
            return True
        except Exception as e:
            logger.error(f"[ReportExporter] HTML export failed: {e}")
            return False

    def _generate_html(self, data: dict) -> str:
        """Generate HTML report content."""
        summary = data.get("summary", {})
        details = data.get("details", [])
        html = f"""<!DOCTYPE html>
<html>
<head>
    <title>AI 探索性测试报告</title>
    <style>
        body {{ font-family: Arial; margin: 20px; }}
        .metric {{ display: inline-block; margin: 10px; padding: 10px; border: 1px solid #ccc; }}
        .pass {{ color: green; }}
        .fail {{ color: red; }}
    </style>
</head>
<body>
    <h1>AI 探索性测试报告</h1>
    <div class="metric">模块数: {summary.get('total_modules', 0)}</div>
    <div class="metric">页面数: {summary.get('total_pages', 0)}</div>
    <div class="metric">场景数: {summary.get('total_scenarios', 0)}</div>
    <div class="metric">通过: <span class="pass">{summary.get('total_passed', 0)}</span></div>
    <div class="metric">失败: <span class="fail">{summary.get('total_failed', 0)}</span></div>
    <h2>详细结果</h2>
    <table border="1">
        <tr><th>模块</th><th>页面</th><th>场景</th><th>通过</th><th>状态</th></tr>
"""
        for detail in details:
            status = "✅" if detail.get("status") == "success" else "❌"
            html += f"""        <tr>
            <td>{detail.get('module', '')}</td>
            <td>{detail.get('pages', 0)}</td>
            <td>{detail.get('scenarios', 0)}</td>
            <td>{detail.get('passed', 0)}</td>
            <td>{status}</td>
        </tr>
"""
        html += """    </table>
</body>
</html>"""
        return html
