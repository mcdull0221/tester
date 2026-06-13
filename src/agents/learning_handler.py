"""LearningHandler — dual-channel learning from execution feedback.

Channel 1: Execution history learning
- Analyze success/failure patterns
- Update POKB selectors
- Track mode effectiveness

Channel 2: Business knowledge learning
- Extract page structure knowledge
- Extract business flow knowledge
- Update knowledge base (RAG)
"""
from __future__ import annotations
import json
from typing import Optional, TYPE_CHECKING
from loguru import logger

if TYPE_CHECKING:
    from src.drivers.pokb import PageObjectKB
    from src.knowledge.rag_engine import RAGEngine
    from src.storage.learning_store import LearningStore
    from src.storage.case_model import ExecutionResult


class LearningHandler:
    """Handle learning mode — update POKB and knowledge base from feedback."""

    def __init__(
        self,
        pokb: "PageObjectKB",
        rag_engine: "RAGEngine",
        learning_store: "LearningStore",
    ):
        self._pokb = pokb
        self._rag_engine = rag_engine
        self._learning_store = learning_store

    def learn(self, execution_result: "ExecutionResult",
              feedback: str = "") -> dict:
        """Learn from an execution result.

        Args:
            execution_result: The execution result to learn from
            feedback: Optional human feedback

        Returns:
            Learning update summary
        """
        # Analyze execution
        analysis = self.analyze_execution(execution_result)

        # Generate POKB update suggestions
        pokb_updates = []
        for failed_step in analysis.get("failed_steps", []):
            suggestion = self.suggest_pokb_update(
                page_url="",
                element_name=failed_step.get("selector_hint", ""),
                old_selector=failed_step.get("selector", ""),
                error=failed_step.get("error", ""),
            )
            pokb_updates.append(suggestion)

        # Save learning record
        record_id = self.save_record(
            exec_id=execution_result.case_id,
            update_type="execution_analysis",
            update_detail=json.dumps(analysis, ensure_ascii=False),
        )

        return {
            "record_id": record_id,
            "analysis": analysis,
            "pokb_updates": pokb_updates,
            "recommendations": self._generate_recommendations(analysis),
        }

    def analyze_execution(self, result: "ExecutionResult") -> dict:
        """Analyze execution result for patterns.

        Returns:
            Analysis dict with success_rate, failed_steps, etc.
        """
        total = len(result.step_results)
        passed = sum(1 for s in result.step_results if s.result == "通过")
        failed_steps = [
            {
                "step": s.step,
                "result": s.result,
                "error": s.error,
                "selector_hint": "",
                "selector": "",
            }
            for s in result.step_results if s.result != "通过"
        ]

        return {
            "case_id": result.case_id,
            "total_steps": total,
            "passed_steps": passed,
            "failed_steps": failed_steps,
            "success_rate": passed / total if total > 0 else 0.0,
            "overall_result": result.result,
            "runner_used": result.runner_used,
        }

    def suggest_pokb_update(self, page_url: str, element_name: str,
                            old_selector: str, error: str) -> dict:
        """Suggest a POKB update for a failed element.

        Returns:
            Update suggestion dict
        """
        return {
            "action": "update" if old_selector else "add",
            "page_url": page_url,
            "element_name": element_name,
            "old_selector": old_selector,
            "error": error,
            "reason": f"Selector failed: {error}",
        }

    def save_record(self, exec_id: str = "", update_type: str = "",
                    update_detail: str = "") -> int:
        """Save a learning record."""
        return self._learning_store.insert(
            exec_id=exec_id,
            update_type=update_type,
            update_detail=update_detail,
        )

    def _generate_recommendations(self, analysis: dict) -> list[str]:
        """Generate recommendations based on analysis."""
        recommendations = []

        if analysis["success_rate"] < 0.5:
            recommendations.append(
                "执行成功率低于50%，建议爬取页面充实POKB数据"
            )

        if analysis["runner_used"] == "midscene":
            recommendations.append(
                "使用了Midscene模式，建议将成功的选择器保存到POKB以降低成本"
            )

        if len(analysis["failed_steps"]) > 2:
            recommendations.append(
                f"有{len(analysis['failed_steps'])}个步骤失败，建议检查页面结构是否变更"
            )

        return recommendations
