"""MetricsEngine — 聪明度指标计算和追踪。"""
from __future__ import annotations
from datetime import datetime
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.storage.experience_store import ExperienceStore
    from src.storage.knowledge_graph_store import KnowledgeGraphStore

# VL 模型 token 估算（基于 doubao-seed-2.0-code 典型输出）
_VL_TOKEN_ESTIMATE = {
    "query_page":  {"input": 2000, "output": 300},   # 页面分析（含截图描述）
    "act_planning": {"input": 1500, "output": 200},   # 操作执行
    "assert_page":  {"input": 1000, "output": 100},   # 缺陷检测
    "llm_think":    {"input": 1500, "output": 200},   # LLM Brain 思考
}


class MetricsEngine:
    """Compute and track smartness metrics for the exploration platform."""

    def __init__(self, experience_store: ExperienceStore,
                 knowledge_store: KnowledgeGraphStore):
        self._exp = experience_store
        self._kg = knowledge_store
        # 本次探索的 VL 调用计数
        self._call_counts: dict[str, int] = {
            "query_page": 0,
            "act_planning": 0,
            "assert_page": 0,
            "llm_think": 0,
        }
        self._total_input_tokens = 0
        self._total_output_tokens = 0

    def record_vl_call(self, call_type: str):
        """Record a single VL/LLM call. call_type: query_page|act_planning|assert_page|llm_think."""
        if call_type not in self._call_counts:
            return
        self._call_counts[call_type] += 1
        est = _VL_TOKEN_ESTIMATE.get(call_type, {"input": 0, "output": 0})
        self._total_input_tokens += est["input"]
        self._total_output_tokens += est["output"]

    def get_token_summary(self) -> dict:
        """Return current token usage summary."""
        return {
            "call_counts": dict(self._call_counts),
            "total_calls": sum(self._call_counts.values()),
            "estimated_input_tokens": self._total_input_tokens,
            "estimated_output_tokens": self._total_output_tokens,
            "estimated_total_tokens": self._total_input_tokens + self._total_output_tokens,
        }

    def record_exploration_metrics(self, path_id: str):
        """Record metrics from a completed exploration path."""
        path_row = self._kg._conn.execute(
            "SELECT * FROM exploration_paths WHERE path_id = ?",
            (path_id,),
        ).fetchone()
        if not path_row:
            return
        path = dict(path_row)

        today = datetime.now().strftime("%Y-%m-%d")
        step_count = max(path.get("step_count", 1), 1)
        pages = max(path.get("pages_discovered", 0), 1)
        cases = path.get("cases_generated", 0)

        efficiency = round(pages / step_count, 3)
        self._exp.save_metric(today, "efficiency", efficiency, "web")

        case_yield = round(cases / step_count, 3)
        self._exp.save_metric(today, "case_yield", case_yield, "web")

        self._exp.save_metric(today, "page_diversity", pages, "web")

        # 持久化 token 用量
        token_summary = self.get_token_summary()
        self._exp.save_metric(today, "vl_calls", token_summary["total_calls"], "web")
        self._exp.save_metric(today, "input_tokens", token_summary["estimated_input_tokens"], "web")
        self._exp.save_metric(today, "output_tokens", token_summary["estimated_output_tokens"], "web")
        self._exp.save_metric(today, "total_tokens", token_summary["estimated_total_tokens"], "web")

        # 按类型记录调用次数
        for call_type, count in self._call_counts.items():
            if count > 0:
                self._exp.save_metric(today, f"calls_{call_type}", count, "web")

    def get_dashboard_metrics(self, days: int = 30) -> dict:
        """Return aggregated metrics for dashboard display."""
        eff_trend = self._exp.get_metric_trend("efficiency", days=days)
        reuse_trend = self._exp.get_metric_trend("reuse_rate", days=days)
        defect_trend = self._exp.get_metric_trend("defect_rate", days=days)
        token_trend = self._exp.get_metric_trend("total_tokens", days=days)
        vl_calls_trend = self._exp.get_metric_trend("vl_calls", days=days)

        latest_eff = eff_trend[-1]["metric_value"] if eff_trend else 0.0
        latest_reuse = reuse_trend[-1]["metric_value"] if reuse_trend else 0.0
        latest_tokens = token_trend[-1]["metric_value"] if token_trend else 0
        latest_calls = vl_calls_trend[-1]["metric_value"] if vl_calls_trend else 0

        return {
            "efficiency_trend": eff_trend,
            "reuse_trend": reuse_trend,
            "defect_trend": defect_trend,
            "token_trend": token_trend,
            "vl_calls_trend": vl_calls_trend,
            "latest_efficiency": latest_eff,
            "latest_reuse_rate": latest_reuse,
            "latest_total_tokens": int(latest_tokens),
            "latest_vl_calls": int(latest_calls),
        }
