"""ExperienceExtractor — 探索完成后分析轨迹，提取经验。"""
from __future__ import annotations
import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.core.explorer.rule_engine import RuleEngine
    from src.storage.experience_store import ExperienceStore
    from src.storage.knowledge_graph_store import KnowledgeGraphStore


class ExperienceExtractor:
    """Post-process exploration trajectories to extract experience."""

    def __init__(self, rule_engine: RuleEngine,
                 experience_store: ExperienceStore,
                 knowledge_store: KnowledgeGraphStore):
        self._rule_engine = rule_engine
        self._exp = experience_store
        self._kg = knowledge_store

    def analyze_path(self, path_id: str) -> dict | None:
        """Analyze a completed exploration path and extract experience."""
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
        if not steps:
            return None

        success_steps = [s for s in steps if s.get("success")]
        failure_steps = [s for s in steps if not s.get("success")]

        rules = self._rule_engine.extract_rules_from_path(path_id)

        failure_patterns = self._extract_failure_patterns(failure_steps)

        total = len(steps)
        success_count = len(success_steps)
        pages = set(s.get("to_url", "") for s in steps if s.get("to_url"))
        quality_score = self._compute_quality_score(
            success_count, total, len(pages), len(rules)
        )

        summary = (
            f"探索了 {len(pages)} 个页面，执行 {total} 步，"
            f"成功 {success_count} 步，提取 {len(rules)} 条规则，"
            f"发现 {len(failure_patterns)} 个失败模式"
        )

        success_paths = [r.get("description", "") for r in rules]

        lessons = []
        if failure_patterns:
            lessons.append(f"注意避免: {failure_patterns[0].get('symptom', '')}")

        self._exp.save_experience_summary(
            path_id=path_id,
            summary=summary,
            success_paths=json.dumps(success_paths, ensure_ascii=False),
            failure_patterns=json.dumps(failure_patterns, ensure_ascii=False),
            lessons_learned=json.dumps(lessons, ensure_ascii=False),
            quality_score=quality_score,
        )

        for fp in failure_patterns:
            self._exp.save_defect_pattern(
                pattern_name=fp["name"],
                symptom=fp["symptom"],
                trigger_condition=fp["trigger"],
                severity="P2",
                sample_urls=fp.get("url", ""),
            )

        return {
            "rules_extracted": len(rules),
            "failure_patterns": len(failure_patterns),
            "quality_score": quality_score,
            "summary": summary,
        }

    def _extract_failure_patterns(self, failure_steps: list[dict]) -> list[dict]:
        patterns = []
        for step in failure_steps:
            element = step.get("element_text", "unknown")
            url = step.get("from_url", "")
            patterns.append({
                "name": f"操作失败: {element[:20]}",
                "symptom": f"执行 '{element}' 时失败",
                "trigger": f"{step.get('action', 'aiAct')} 操作",
                "url": url,
            })
        return patterns[:5]

    def _compute_quality_score(self, success: int, total: int,
                               pages: int, rules: int) -> float:
        if total == 0:
            return 0.0
        success_rate = success / total
        page_diversity = min(pages / 5, 1.0)
        rule_yield = min(rules / 3, 1.0)
        return round(
            success_rate * 0.4 + page_diversity * 0.3 + rule_yield * 0.3,
            2,
        )
