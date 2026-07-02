"""ReportGenerator — 探索报告生成（Markdown 格式，含截图引用 + Midscene 报告链接）。"""
from __future__ import annotations
import json
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.storage.experience_store import ExperienceStore
    from src.storage.knowledge_graph_store import KnowledgeGraphStore


class ReportGenerator:
    """Generate comprehensive Markdown exploration reports."""

    def __init__(self, experience_store: ExperienceStore,
                 knowledge_store: KnowledgeGraphStore):
        self._exp = experience_store
        self._kg = knowledge_store

    def generate(self, path_id: str) -> str | None:
        """Generate a comprehensive Markdown report for an exploration path."""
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

        summary_row = self._exp._conn.execute(
            "SELECT * FROM experience_summaries WHERE path_id = ?",
            (path_id,),
        ).fetchone()
        summary = dict(summary_row) if summary_row else {}

        rules = self._exp._conn.execute(
            "SELECT * FROM exploration_rules WHERE source_paths LIKE ?",
            (f"%{path_id}%",),
        ).fetchall()
        rules = [dict(r) for r in rules]

        # Get defect patterns
        defects = self._exp._conn.execute(
            "SELECT * FROM defect_patterns ORDER BY occurrence_count DESC LIMIT 10"
        ).fetchall()
        defects = [dict(d) for d in defects]

        # Find latest Midscene HTML report
        midscene_report = self._find_latest_midscene_report()

        # Build report
        lines = []
        lines.append(f"# 探索报告: {path_id}")
        lines.append("")

        # ── Overview ──────────────────────────────────────
        lines.append("## 概览")
        lines.append("")
        lines.append(f"- **目标 URL**: {path.get('target', 'N/A')}")
        lines.append(f"- **策略**: {path.get('strategy', 'N/A')}")
        lines.append(f"- **状态**: {path.get('status', 'N/A')}")
        lines.append(f"- **总步数**: {path.get('step_count', 0)}")
        lines.append(f"- **发现页面**: {path.get('pages_discovered', 0)}")
        lines.append(f"- **深度探索**: {path.get('pages_deep_explored', 0)}")
        lines.append(f"- **生成用例**: {path.get('cases_generated', 0)}")
        lines.append(f"- **覆盖率**: {path.get('coverage_pct', 0):.1f}%")
        if summary:
            lines.append(f"- **质量评分**: {summary.get('quality_score', 0):.2f}")
        if midscene_report:
            lines.append(f"- **Midscene 报告**: `{midscene_report}`")
        lines.append("")

        # ── Execution Summary ─────────────────────────────
        pass_count = sum(1 for s in steps if s.get("success"))
        fail_count = sum(1 for s in steps if not s.get("success"))
        skip_count = sum(1 for s in steps if s.get("action") == "skipped")
        lines.append("## 执行摘要")
        lines.append("")
        lines.append(f"| 指标 | 数值 |")
        lines.append(f"|------|------|")
        lines.append(f"| 总步数 | {len(steps)} |")
        lines.append(f"| 成功 | {pass_count} ({pass_count/max(len(steps),1)*100:.0f}%) |")
        lines.append(f"| 失败 | {fail_count} ({fail_count/max(len(steps),1)*100:.0f}%) |")
        lines.append(f"| 跳过(重复) | {skip_count} |")
        lines.append(f"| 发现页面 | {path.get('pages_discovered', 0)} |")
        lines.append(f"| 生成用例 | {path.get('cases_generated', 0)} |")
        lines.append(f"| 提取规则 | {len(rules)} |")
        lines.append(f"| 缺陷模式 | {len(defects)} |")
        lines.append("")

        # ── Steps Detail ──────────────────────────────────
        lines.append("## 步骤详情")
        lines.append("")
        if steps:
            lines.append("| # | 操作 | 指令 | 页面 | 结果 |")
            lines.append("|---|------|------|------|------|")
            for s in steps:
                success = "✅" if s.get("success") else ("⏭️" if s.get("action") == "skipped" else "❌")
                element = (s.get("element_text", "") or "")[:40]
                page_type = (s.get("from_page_type", "") or "")[:10]
                action = s.get("action", "?")
                lines.append(f"| {s.get('step_number', '?')} | {action} | {element} | {page_type} | {success} |")
        else:
            lines.append("无步骤记录。")
        lines.append("")

        # ── Pages Discovered ──────────────────────────────
        lines.append("## 发现页面")
        lines.append("")
        pages = self._kg._conn.execute(
            "SELECT * FROM page_tree_nodes ORDER BY explored_at"
        ).fetchall()
        pages = [dict(p) for p in pages]
        if pages:
            lines.append("| 页面类型 | URL | 元素数 | 深度 |")
            lines.append("|----------|-----|--------|------|")
            for p in pages:
                url = (p.get("url", "") or "")[:50]
                el_count = len(json.loads(p.get("elements_json", "[]") or "[]"))
                lines.append(f"| {p.get('page_type', '?')} | {url} | {el_count} | {p.get('depth', '?')} |")
        else:
            lines.append("无页面记录。")
        lines.append("")

        # ── Test Cases Generated ──────────────────────────
        lines.append("## 生成用例")
        lines.append("")
        cases = self._kg._conn.execute(
            "SELECT * FROM test_cases WHERE exploration_path = ? ORDER BY id",
            (path_id,),
        ).fetchall()
        cases = [dict(c) for c in cases]
        if cases:
            lines.append("| 用例名称 | 优先级 | 来源页面 |")
            lines.append("|----------|--------|----------|")
            for c in cases:
                name = (c.get("name", "") or "")[:40]
                page = (c.get("page_url", "") or "")[:40]
                lines.append(f"| {name} | {c.get('priority', '?')} | {page} |")
        else:
            lines.append("无用例生成。")
        lines.append("")

        # ── Defects Found ─────────────────────────────────
        if defects:
            lines.append("## 发现缺陷模式")
            lines.append("")
            lines.append("| 缺陷 | 症状 | 触发条件 | 严重度 | 次数 |")
            lines.append("|------|------|----------|--------|------|")
            for d in defects:
                lines.append(f"| {d.get('pattern_name', '')[:30]} | {d.get('symptom', '')[:30]} | {d.get('trigger_condition', '')[:20]} | {d.get('severity', 'P2')} | {d.get('occurrence_count', 0)} |")
            lines.append("")

        # ── Rules Extracted ───────────────────────────────
        lines.append("## 提取规则")
        lines.append("")
        if rules:
            for r in rules:
                kw = r.get("keywords", "")
                kw_str = f" `{kw[:30]}`" if kw else ""
                lines.append(f"- **[{r.get('page_pattern', '?')}]** {r.get('description', '')}{kw_str}")
        else:
            lines.append("无规则提取。")
        lines.append("")

        # ── Lessons Learned ───────────────────────────────
        if summary:
            lessons = summary.get("lessons_learned", "[]")
            if lessons and lessons != "[]":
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

        # ── Summary ───────────────────────────────────────
        lines.append("---")
        lines.append(f"*报告生成于探索完成时 | 路径 ID: {path_id}*")

        return "\n".join(lines)

    def _find_latest_midscene_report(self) -> str | None:
        """Find the latest Midscene HTML report file."""
        report_dir = Path("midscene_run/report")
        if not report_dir.exists():
            return None
        html_files = sorted(report_dir.glob("midscene_*.html"), key=lambda f: f.stat().st_mtime, reverse=True)
        if html_files:
            return str(html_files[0])
        return None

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
