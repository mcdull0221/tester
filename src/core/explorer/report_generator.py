"""ReportGenerator — 探索报告生成（Markdown 格式）。"""
from __future__ import annotations
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.storage.experience_store import ExperienceStore
    from src.storage.knowledge_graph_store import KnowledgeGraphStore


class ReportGenerator:
    """Generate Markdown exploration reports."""

    def __init__(self, experience_store: ExperienceStore,
                 knowledge_store: KnowledgeGraphStore):
        self._exp = experience_store
        self._kg = knowledge_store

    def generate(self, path_id: str) -> str | None:
        """Generate a Markdown report for an exploration path."""
        path_row = self._kg._conn.execute(
            "SELECT * FROM exploration_paths WHERE path_id = ?",
            (path_id,),
        ).fetchone()
        if not path_row:
            return None
        path = dict(path_row)

        steps = self._kg._conn.execute(
            "SELECT * FROM exploration_steps WHERE path_id = ? ORDER BY step_number",
            (path_id,),
        ).fetchall()
        steps = [dict(s) for s in steps]

        # Get experience summary
        summary_row = self._exp._conn.execute(
            "SELECT * FROM experience_summaries WHERE path_id = ?",
            (path_id,),
        ).fetchone()
        summary = dict(summary_row) if summary_row else {}

        # Get rules extracted
        rules = self._exp._conn.execute(
            "SELECT * FROM exploration_rules WHERE source_paths LIKE ?",
            (f"%{path_id}%",),
        ).fetchall()
        rules = [dict(r) for r in rules]

        # Build report
        lines = []
        lines.append(f"# 探索报告: {path_id}")
        lines.append("")

        # Overview
        lines.append("## 概览")
        lines.append("")
        lines.append(f"- **目标 URL**: {path.get('target', 'N/A')}")
        lines.append(f"- **策略**: {path.get('strategy', 'N/A')}")
        lines.append(f"- **状态**: {path.get('status', 'N/A')}")
        lines.append(f"- **总步数**: {path.get('step_count', 0)}")
        lines.append(f"- **发现页面**: {path.get('pages_discovered', 0)}")
        lines.append(f"- **生成用例**: {path.get('cases_generated', 0)}")
        lines.append(f"- **覆盖率**: {path.get('coverage_pct', 0):.1f}%")
        if summary:
            lines.append(f"- **质量评分**: {summary.get('quality_score', 0):.2f}")
        lines.append("")

        # Steps detail
        lines.append("## 步骤详情")
        lines.append("")
        if steps:
            lines.append("| 步骤 | 操作 | 元素 | 结果 |")
            lines.append("|------|------|------|------|")
            for s in steps:
                success = "PASS" if s.get("success") else "FAIL"
                element = (s.get("element_text", "") or "")[:30]
                lines.append(f"| {s.get('step_number', '?')} | {s.get('action', '?')} | {element} | {success} |")
        else:
            lines.append("无步骤记录。")
        lines.append("")

        # Rules summary
        lines.append("## 提取规则")
        lines.append("")
        if rules:
            for r in rules:
                lines.append(f"- **{r.get('page_pattern', '?')}**: {r.get('description', '')}")
        else:
            lines.append("无规则提取。")
        lines.append("")

        # Lessons learned
        if summary:
            lessons = summary.get("lessons_learned", "[]")
            if lessons and lessons != "[]":
                import json
                try:
                    lesson_list = json.loads(lessons) if isinstance(lessons, str) else lessons
                except Exception:
                    lesson_list = []
                if lesson_list:
                    lines.append("## 经验教训")
                    lines.append("")
                    for lesson in lesson_list:
                        lines.append(f"- {lesson}")
                    lines.append("")

        return "\n".join(lines)

    def generate_and_save(self, path_id: str, output_dir: str = "data/reports") -> str | None:
        """Generate report and save to file. Returns file path."""
        report = self.generate(path_id)
        if not report:
            return None

        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        filepath = out / f"{path_id}.md"
        filepath.write_text(report, encoding="utf-8")
        return str(filepath)
