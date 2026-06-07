"""Phase 5 — Diagnostic agent for failure analysis.

Follows the CaseGenerationAgent 5-step pattern:
  1. collect context (exec result + DOM + history)
  2. clean DOM for LLM (reuse self_healing patterns)
  3. build prompt (from prompts/diagnostic.yaml)
  4. call LLM (via LLMClient, stub fallback)
  5. parse output → DiagnosisResult

Design:
- Stub-first: without API key, returns deterministic stub diagnosis
- Follows LLMClient.chat() pattern — never throws
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from src.ai.llm_client import LLMClient


# ── Diagnosis Result ────────────────────────────────────────

@dataclass(frozen=True)
class DiagnosisResult:
    """Result of AI-powered failure diagnosis."""
    is_bug: bool
    """Whether this is a product defect (vs. test env / selector issue)."""
    root_cause: str
    """Root cause classification: 选择器失效 | 页面结构变更 | 超时 | 断言失败 | 环境问题 | 未知."""
    confidence: float
    """LLM-provided confidence estimate (0.0–1.0)."""
    suggestion: str
    """Suggested fix or next step."""
    should_create_defect: bool
    """Whether the system should auto-create a defect record."""
    raw_output: str = ""
    """Raw LLM response for debugging."""


# ── Diagnostic Agent ─────────────────────────────────────────

class DiagnosticAgent:
    """AI-powered failure diagnosis using the LLMClient.

    Usage:
        agent = DiagnosticAgent()
        diagnosis = agent.diagnose("EXEC-20260522-0001")
        print(diagnosis.suggestion)
    """

    ROOT_CAUSES = ("选择器失效", "页面结构变更", "超时", "断言失败", "环境问题", "未知")

    def __init__(self, llm_client: LLMClient | None = None):
        self._llm = llm_client or LLMClient()
        self._system_prompt = self._load_prompt_template()

    def diagnose(self, exec_id: str) -> DiagnosisResult:
        """Diagnose a failed execution record.

        Args:
            exec_id: Execution record ID to diagnose.

        Returns:
            DiagnosisResult with root cause analysis.
        """
        # Step 1: Collect context
        context = self._collect_context(exec_id)
        if context is None:
            return DiagnosisResult(
                is_bug=False,
                root_cause="未知",
                confidence=0.0,
                suggestion="执行记录不存在",
                should_create_defect=False,
            )

        # Step 2: Build prompt
        user_message = self._build_user_message(context)

        # Step 3: Call LLM
        raw = self._call_llm(self._system_prompt, user_message)

        # Step 4: Parse output
        diagnosis = self._parse_output(raw)

        logger.info(
            f"[DiagnosticAgent] {exec_id}: is_bug={diagnosis.is_bug}, "
            f"root_cause={diagnosis.root_cause}, confidence={diagnosis.confidence}"
        )
        return diagnosis

    # ── Step 1: Collect Context ──────────────────────────────

    def _collect_context(self, exec_id: str) -> dict | None:
        """Collect all relevant data for diagnosis."""
        from src.storage.execution_store import ExecutionStore

        store = ExecutionStore()
        record = store.get(exec_id)
        store.close()

        if record is None:
            return None

        context = {
            "exec_id": exec_id,
            "case_id": record.get("case_id", ""),
            "exec_result": record.get("exec_result", ""),
            "fail_reason": record.get("fail_reason", ""),
            "fail_screenshot": record.get("fail_screenshot", ""),
            "step_results": record.get("step_results", []),
            "exec_at": record.get("exec_at", ""),
            "session_id": record.get("session_id", ""),
        }

        # Collect recent execution history for same case
        if context["case_id"]:
            from src.storage.execution_store import ExecutionStore
            store2 = ExecutionStore()
            history = store2.get_by_case(context["case_id"], limit=5)
            store2.close()
            context["recent_history"] = [
                {"exec_id": h.get("exec_id", ""), "exec_result": h.get("exec_result", ""),
                 "fail_reason": h.get("fail_reason", ""), "exec_at": h.get("exec_at", "")}
                for h in history
            ]

        return context

    # ── Step 2: Build Prompt ─────────────────────────────────

    def _build_user_message(self, context: dict) -> str:
        """Build a structured user message from execution context."""
        parts = [f"## 执行失败分析请求", f""]

        # Failed step details
        step_results = context.get("step_results", [])
        if step_results:
            parts.append("### 步骤执行结果")
            for sr in step_results:
                step = sr.get("step", "")
                result = sr.get("result", "")
                error = sr.get("error", "")
                dur = sr.get("duration_ms", 0)
                marker = "❌" if result in ("失败", "错误") else "✅"
                parts.append(f"- {marker} 步骤: {step}")
                parts.append(f"  - 结果: {result} ({dur}ms)")
                if error:
                    parts.append(f"  - 错误: {error}")

        # Fail reason
        if context.get("fail_reason"):
            parts.append("")
            parts.append("### 失败原因")
            parts.append(context["fail_reason"])

        # Recent history
        history = context.get("recent_history", [])
        if history:
            parts.append("")
            parts.append("### 最近执行历史")
            for h in history[:5]:
                parts.append(f"- {h['exec_id']}: {h['exec_result']} @ {h['exec_at'][:19]}")
                if h.get("fail_reason"):
                    parts.append(f"  - {h['fail_reason'][:120]}")

        # Metadata
        parts.append("")
        parts.append("### 执行信息")
        parts.append(f"- 执行ID: {context['exec_id']}")
        parts.append(f"- 用例ID: {context['case_id']}")
        parts.append(f"- 执行时间: {context.get('exec_at', '')[:19]}")
        parts.append(f"- 会话ID: {context.get('session_id', '')}")

        return "\n".join(parts)

    # ── Step 3: Call LLM ─────────────────────────────────────

    def _call_llm(self, system: str, user: str) -> str:
        """Delegate to LLMClient. Falls back to stub if no API key."""
        return self._llm.chat(
            system=system,
            user=user,
            model=None,  # Let LLMClient pick from env (OPENAI_MODEL / ANTHROPIC_MODEL)
            temperature=0.1,
            max_tokens=1024,
        )

    # ── Step 4: Parse Output ──────────────────────────────────

    def _parse_output(self, raw: str) -> DiagnosisResult:
        """Parse LLM output into a DiagnosisResult.

        Three-tier parsing (same pattern as CaseGenerationAgent):
        1. Direct JSON parse
        2. Extract from markdown code block
        3. Stub fallback
        """
        # Tier 1: Direct JSON
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and "root_cause" in data:
                return DiagnosisResult(
                    is_bug=data.get("is_bug", False),
                    root_cause=data.get("root_cause", "未知"),
                    confidence=float(data.get("confidence", 0.5)),
                    suggestion=data.get("suggestion", ""),
                    should_create_defect=data.get("should_create_defect", False),
                    raw_output=raw,
                )
        except (json.JSONDecodeError, ValueError):
            pass

        # Tier 2: Extract from markdown code block
        import re
        m = re.search(r'```(?:json)?\s*([\s\S]*?)```', raw)
        if m:
            try:
                data = json.loads(m.group(1))
                if isinstance(data, dict) and "root_cause" in data:
                    return DiagnosisResult(
                        is_bug=data.get("is_bug", False),
                        root_cause=data.get("root_cause", "未知"),
                        confidence=float(data.get("confidence", 0.5)),
                        suggestion=data.get("suggestion", ""),
                        should_create_defect=data.get("should_create_defect", False),
                        raw_output=raw,
                    )
            except (json.JSONDecodeError, ValueError):
                pass

        # Tier 3: Stub fallback
        logger.warning(f"[DiagnosticAgent] Could not parse LLM output, using stub")
        return DiagnosisResult(
            is_bug=True,
            root_cause="选择器失效",
            confidence=0.7,
            suggestion="[Stub diagnosis] 疑似选择器失效，建议检查页面元素是否存在或已变更。",
            should_create_defect=True,
            raw_output=raw,
        )

    # ── Prompt Template ───────────────────────────────────────

    def _load_prompt_template(self) -> str:
        """Load the diagnostic system prompt from YAML template."""
        prompt_path = Path("prompts/diagnostic.yaml")
        if prompt_path.exists():
            import yaml
            with open(prompt_path, 'r', encoding='utf-8') as f:
                template = yaml.safe_load(f)
                if isinstance(template, dict) and "system" in template:
                    return template["system"]
        return _DEFAULT_SYSTEM_PROMPT


# ── Default System Prompt (embedded fallback) ────────────────

_DEFAULT_SYSTEM_PROMPT = """你是自动化测试诊断专家。分析以下测试执行失败日志，判断根因。

## 根因分类
- 选择器失效: CSS/XPath选择器找不到目标元素
- 页面结构变更: 页面DOM结构发生重大变化
- 超时: 页面加载或元素等待超时
- 断言失败: 预期值与实际值不匹配
- 环境问题: 网络、服务器、浏览器等外部问题
- 未知: 无法确定根因

## 输出格式 (JSON)
{
  "is_bug": true/false,
  "root_cause": "选择器失效|页面结构变更|超时|断言失败|环境问题|未知",
  "confidence": 0.0-1.0,
  "suggestion": "具体修复建议",
  "should_create_defect": true/false
}

## 判断规则
- 选择器失效且用例上次通过 → is_bug=false (环境波动), should_create_defect=false
- 断言失败 + 预期值明确 → is_bug=true, should_create_defect=true
- 连续3次以上同样失败 → is_bug=true
- 超时 + 无明确错误 → is_bug=false (网络波动)
"""
