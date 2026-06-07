"""AI Case Generation Agent — generates test cases from knowledge base context.

Multi-phase pipeline (enable_test_point_design=True, default):
  Phase 0: Gather review feedback from existing cases
  Phase 1: Design test points (LLM Call 1, test_point_design.yaml)
  Phase 2: Convert test points → cases (LLM Call 2, case_generation.yaml)
  Phase 3: Verify counts (programmatic)
  Phase 4: Save cases + POKB bindings

Legacy single-prompt path (enable_test_point_design=False):
  RAG retrieve → build prompt → LLM call → parse → save
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional, TYPE_CHECKING
import json
import re
import yaml
from pathlib import Path

from src.storage.case_model import TestCase, TestStep
from src.storage.case_store import CaseStore
from src.drivers.pokb import PageObjectKB
from src.knowledge.rag_engine import RAGEngine, SearchResult
from src.utils.config import get_generation_config, get_prompt_templates_dir

if TYPE_CHECKING:
    from src.agents.requirement_reviewer import RequirementReviewResult, UserReviewResponse


SCOPE_CONFIG: dict[str, dict] = {
    "core_happy_path": {
        "target_points": 5,
        "focus": (
            "仅核心正向流程——只覆盖增删改查的正向路径，不包含边界和异常。"
            "跳过兼容性、安全性、性能维度。"
        ),
        "exclude_dimensions": ["兼容", "安全", "性能"],
    },
    "positive_boundary_exception": {
        "target_points": 15,
        "focus": (
            "正向流程 + 关键边界 + 主要异常——覆盖正向 CRUD、必填校验、"
            "格式校验和最关键的异常场景。"
        ),
        "exclude_dimensions": [],
    },
    "full_coverage": {
        "target_points": 30,
        "focus": (
            "全场景覆盖——正常/边界/异常/并发/权限五维全覆盖，"
            "包含所有字段级和操作级测试点。"
        ),
        "exclude_dimensions": [],
    },
}


@dataclass
class TestPoint:
    """A single test point from the design phase."""

    __test__ = False  # Not a pytest test class

    id: str = ""
    dimension: str = ""       # 功能|易用|兼容|安全|性能
    category: str = ""        # 业务逻辑|交互体验|技术实现
    direction: str = ""       # 正向|逆向
    target: str = ""          # 目标字段/功能名
    description: str = ""     # 具体测试目标
    expected_behavior: str = ""  # 预期行为
    priority_hint: str = "P2"
    scenario_type: str = "positive"
    coverages: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, d: dict) -> "TestPoint":
        return cls(
            id=d.get("id", ""),
            dimension=d.get("dimension", ""),
            category=d.get("category", ""),
            direction=d.get("direction", ""),
            target=d.get("target", ""),
            description=d.get("description", ""),
            expected_behavior=d.get("expected_behavior", ""),
            priority_hint=d.get("priority_hint", "P2"),
            scenario_type=d.get("scenario_type", "positive"),
            coverages=d.get("coverages", []),
        )


@dataclass
class GenerationResult:
    """Output of a case generation run."""

    case_ids: list[str] = field(default_factory=list)
    pokb_ids: list[str] = field(default_factory=list)
    raw_output: str = ""
    error: str = ""
    status: str = "success"  # success | partial | error

    # Multi-phase fields
    test_points: list[TestPoint] = field(default_factory=list)
    count_verification: dict = field(default_factory=dict)


class CaseGenerationAgent:
    """AI-powered test case generation agent.

    Multi-phase flow (default):
      0. Gather review feedback from existing cases
      1. Design test points via LLM (test_point_design.yaml)
      2. Convert test points → cases via LLM (case_generation.yaml)
      3. Verify case count matches test point count (programmatic)
      4. Save to CaseStore + POKB

    Legacy single-prompt flow (enable_test_point_design=False):
      RAG → prompt → LLM → parse → save
    """

    def __init__(
        self,
        case_store: CaseStore,
        rag_engine: Optional[RAGEngine] = None,
        pokb: Optional[PageObjectKB] = None,
    ):
        self._case_store = case_store
        self._rag_engine = rag_engine
        self._pokb = pokb
        self._gen_config = get_generation_config()
        self._prompts_dir = get_prompt_templates_dir()

    # ── Public API ──────────────────────────────────────

    def generate(
        self,
        module_names: str | list[str] = "",
        max_cases: int = 5,
        scope: str = "positive_boundary_exception",
        project_name: str = "",
        context: Optional[str] = None,
        enable_test_point_design: bool = True,
        requirement_review: Optional["RequirementReviewResult"] = None,
        user_responses: Optional["UserReviewResponse"] = None,
        **kwargs,  # backward compat: accepts module_name=
    ) -> GenerationResult:
        """Generate test cases for one or more modules.

        Args:
            module_names: Module name(s) (e.g., "登录模块" or ["登录", "首页"]).
                When a list is provided, each module is processed independently
                and results are merged.
                Backward compat: the deprecated ``module_name`` kwarg maps here.
            max_cases: Maximum number of cases (used in legacy mode and as hint).
            scope: Coverage scope — one of "core_happy_path",
                "positive_boundary_exception" (default), or "full_coverage".
            project_name: Optional project name prefix for module_path
                (e.g., "示例平台" → modules saved as "示例平台/登录模块").
            context: Optional manual context override (skips RAG).
            enable_test_point_design: If True (default), use multi-phase pipeline
                with test point design → case conversion → count verification.
                If False, use legacy single-prompt mode.
            requirement_review: Optional RequirementReviewResult from a prior
                requirement review. Its findings are injected into test point
                design to guide coverage toward identified gaps.
            user_responses: Optional UserReviewResponse with user feedback on
                the requirement review.

        Returns:
            GenerationResult with generated case IDs, test_points (multi-phase),
            and count_verification (multi-phase).
        """
        # Backward compat: map deprecated module_name → module_names
        if "module_name" in kwargs and not module_names:
            module_names = kwargs["module_name"]
        # Normalize to list
        if isinstance(module_names, str):
            modules = [module_names]
        else:
            modules = list(module_names) if module_names else []

        if not modules:
            result = GenerationResult()
            result.status = "error"
            result.error = "No module names provided"
            return result

        # Fallback: use project_name as single module if no modules extracted
        if not modules and project_name:
            modules = [project_name]

        # Generate for each module and merge
        merged = GenerationResult()
        for mod_name in modules:
            mod_result = self._generate_single(
                module_name=mod_name,
                max_cases=max_cases,
                scope=scope,
                project_name=project_name,
                context=context,
                enable_test_point_design=enable_test_point_design,
                requirement_review=requirement_review,
                user_responses=user_responses,
            )
            merged.case_ids.extend(mod_result.case_ids)
            merged.pokb_ids.extend(mod_result.pokb_ids)
            merged.test_points.extend(mod_result.test_points)
            if mod_result.raw_output:
                merged.raw_output = mod_result.raw_output
            if mod_result.error:
                merged.error = mod_result.error
            if mod_result.status != "success":
                merged.status = mod_result.status

        if not merged.case_ids and not merged.test_points:
            merged.status = "error"
            if not merged.error:
                merged.error = "No cases generated for any module"

        return merged

    def _generate_single(
        self,
        module_name: str,
        max_cases: int = 5,
        scope: str = "positive_boundary_exception",
        project_name: str = "",
        context: Optional[str] = None,
        enable_test_point_design: bool = True,
        requirement_review: Optional["RequirementReviewResult"] = None,
        user_responses: Optional["UserReviewResponse"] = None,
    ) -> GenerationResult:
        """Generate cases for a single module."""
        result = GenerationResult()

        try:
            # Phase 0: Gather review feedback
            review_feedback = self._get_review_feedback(module_name)

            # Format requirement review as context (if provided)
            requirement_review_context = ""
            if requirement_review:
                requirement_review_context = self._format_requirement_review(requirement_review)

            # Format user responses as context (if provided)
            user_responses_context = ""
            if user_responses:
                user_responses_context = user_responses.format_for_prompt()

            # Retrieve context from RAG
            rag_context = context or self._retrieve_context(module_name, max_cases)
            if not rag_context:
                rag_context = "暂无相关需求文档，请基于常识生成基本测试用例。"

            if enable_test_point_design and self._prompts_dir.joinpath("test_point_design.yaml").exists():
                result = self._generate_multi_phase(
                    module_name, max_cases, rag_context, review_feedback,
                    requirement_review_context, user_responses_context, result,
                    scope=scope, project_name=project_name,
                )
            else:
                result = self._generate_legacy(module_name, max_cases, rag_context, result,
                                               project_name=project_name)

        except Exception as e:
            result.status = "error"
            result.error = str(e)

        return result

    # ── Multi-Phase Pipeline ────────────────────────────

    def _generate_multi_phase(
        self,
        module_name: str,
        max_cases: int,
        rag_context: str,
        review_feedback: str,
        requirement_review_context: str,
        user_responses_context: str,
        result: GenerationResult,
        scope: str = "positive_boundary_exception",
        project_name: str = "",
    ) -> GenerationResult:
        """Execute the multi-phase generation pipeline.

        Phase 1: Design test points (LLM Call 1)
        Phase 2: Convert test points → cases (LLM Call 2)
        Phase 3: Verify counts (programmatic)
        Phase 4: Save

        Falls back to legacy mode if LLM is unavailable (stub mode).
        """
        # Phase 1: Design test points
        test_points = self._design_test_points(
            module_name, rag_context, review_feedback, requirement_review_context,
            user_responses_context, scope=scope, project_name=project_name,
        )
        result.test_points = test_points

        if not test_points:
            # Fall back to legacy single-prompt mode when LLM is unavailable
            return self._generate_legacy(module_name, max_cases, rag_context, result,
                                         project_name=project_name)

        # Phase 2: Convert test points → cases
        cases_data = self._convert_test_points_to_cases(test_points, module_name)

        if not cases_data:
            # Fall back to legacy mode
            return self._generate_legacy(module_name, max_cases, rag_context, result,
                                         project_name=project_name)

        # Phase 3: Verify counts
        verify = self._verify_counts(test_points, cases_data)
        result.count_verification = verify

        if not verify["match"]:
            result.status = "partial"
            result.error = (
                f"Count mismatch: expected {verify['expected']} cases "
                f"but got {verify['actual']}. Missing: {verify.get('missing', [])}"
            )

        # Phase 4: Save
        result.case_ids = self._save_cases(cases_data, module_name, project_name=project_name)
        result.pokb_ids = self._save_pokb_bindings(
            self._extract_pokb_bindings(cases_data), module_name
        )

        if not result.case_ids:
            result.status = "partial"
            if not result.error:
                result.error = "No valid cases were parsed from the LLM output"

        return result

    def _generate_legacy(
        self,
        module_name: str,
        max_cases: int,
        rag_context: str,
        result: GenerationResult,
        project_name: str = "",
    ) -> GenerationResult:
        """Legacy single-prompt generation path (backward compatible)."""
        prompt = self._build_prompt(module_name, max_cases, rag_context)
        raw_output = self._call_llm(prompt)
        result.raw_output = raw_output

        parsed = self._parse_output(raw_output)
        result.case_ids = self._save_cases(parsed.get("cases", []), module_name, project_name=project_name)
        result.pokb_ids = self._save_pokb_bindings(parsed.get("pokb_bindings", []), module_name)

        if not result.case_ids:
            result.status = "partial"
            result.error = "No valid cases were parsed from the LLM output"

        return result

    # ── Phase 0: Review Feedback ─────────────────────────

    def _get_review_feedback(self, module_name: str) -> str:
        """Query existing cases for review comments and format as structured feedback.

        Args:
            module_name: Module name to query.

        Returns:
            Formatted review feedback string, or empty string if none found.
        """
        if self._case_store is None:
            return ""

        try:
            existing = self._case_store.get_by_module(module_name)
            commented = [
                c for c in existing
                if getattr(c, "review_comment", "") and getattr(c, "review_comment", "").strip()
            ]
            if not commented:
                return ""

            lines = ["以下是从已评审用例中提取的反馈，新测试点必须修复这些问题：", ""]
            for c in commented:
                lines.append(f"- 用例 [{c.priority}] {c.test_item}")
                lines.append(f"  评审批注: {c.review_comment}")
                lines.append("")
            return "\n".join(lines)
        except Exception:
            return ""

    # ── Phase 1: Test Point Design ──────────────────────

    def _design_test_points(
        self,
        module_name: str,
        rag_context: str,
        review_feedback: str,
        requirement_review_context: str = "",
        user_responses_context: str = "",
        scope: str = "positive_boundary_exception",
        project_name: str = "",
    ) -> list[TestPoint]:
        """Design test points via LLM (Phase 1).

        Uses test_point_design.yaml template. The LLM self-reviews its output
        and returns a merged list of test points.

        Args:
            module_name: Module name.
            rag_context: RAG retrieval context.
            review_feedback: Formatted review feedback from existing cases.
            requirement_review_context: Formatted requirement review findings
                from RequirementReviewAgent (optional).
            user_responses_context: Formatted user feedback on the review
                from UserReviewResponse.format_for_prompt() (optional).
            scope: Coverage scope key (maps to SCOPE_CONFIG).
            project_name: Project name for context.

        Returns:
            List of TestPoint objects.
        """
        template = self._load_template("test_point_design")
        system = template.get("system", "")
        user_template = template.get("user_prompt_template", "")

        # Build scope constraint
        scope_info = SCOPE_CONFIG.get(scope, SCOPE_CONFIG["positive_boundary_exception"])
        scope_desc = scope_info["focus"]
        exclude_dims = scope_info.get("exclude_dimensions", [])
        exclude_note = ""
        if exclude_dims:
            exclude_note = f"\n当前覆盖范围限制：已排除 {', '.join(exclude_dims)} 维度，这些维度的测试点不需要设计。"

        user_prompt = user_template.format(
            module_name=module_name,
            context=rag_context,
            review_feedback=review_feedback or "无（没有已有评审反馈）",
            requirement_review=requirement_review_context or "无（未进行需求评审）",
            user_responses=user_responses_context or "无（用户未提供评审反馈）",
            existing_cases=self._get_existing_cases_summary(module_name),
            scope=scope_desc + exclude_note,
            project_name=project_name or "未指定",
        )

        full_prompt = f"{system}\n\n---\n\n{user_prompt}"
        max_tokens = self._gen_config.get("max_tokens_per_call", 16384)
        raw_output = self._call_llm(full_prompt, max_tokens=max_tokens)

        parsed = self._parse_output(raw_output)
        points_data = parsed.get("test_points", [])

        return [TestPoint.from_dict(p) for p in points_data]

    # ── Phase 2: Test Points → Cases ────────────────────

    def _convert_test_points_to_cases(
        self,
        test_points: list[TestPoint],
        module_name: str,
    ) -> list[dict]:
        """Convert test points to executable test cases via LLM (Phase 2).

        Uses case_generation.yaml template (v3) which focuses on 1:1 conversion.

        Args:
            test_points: List of test points from Phase 1.
            module_name: Module name.

        Returns:
            List of case dicts.
        """
        template = self._load_template("case_generation")
        system = template.get("system", "")
        user_template = template.get("user_prompt_template", "")

        # Serialize test points to JSON for injection
        points_json = json.dumps(
            [
                {
                    "id": tp.id,
                    "dimension": tp.dimension,
                    "category": tp.category,
                    "direction": tp.direction,
                    "target": tp.target,
                    "description": tp.description,
                    "expected_behavior": tp.expected_behavior,
                    "priority_hint": tp.priority_hint,
                    "scenario_type": tp.scenario_type,
                    "coverages": tp.coverages,
                }
                for tp in test_points
            ],
            ensure_ascii=False,
            indent=2,
        )

        user_prompt = user_template.format(
            test_points_json=points_json,
        )

        full_prompt = f"{system}\n\n---\n\n{user_prompt}"
        max_tokens = self._gen_config.get("max_tokens_per_call", 16384)
        raw_output = self._call_llm(full_prompt, max_tokens=max_tokens)

        parsed = self._parse_output(raw_output)
        return parsed.get("cases", [])

    # ── Phase 3: Count Verification ─────────────────────

    def _verify_counts(
        self,
        test_points: list[TestPoint],
        cases_data: list[dict],
    ) -> dict:
        """Verify that case count equals test point count.

        Args:
            test_points: Test points from Phase 1.
            cases_data: Cases from Phase 2.

        Returns:
            Dict with match (bool), expected (int), actual (int),
            and missing (list of unmatched test point IDs).
        """
        expected = len(test_points)
        actual = len(cases_data)
        match = expected == actual

        result = {
            "match": match,
            "expected": expected,
            "actual": actual,
        }

        if not match and expected > actual:
            # Estimate which test points may be missing
            covered_targets: set[str] = set()
            for case in cases_data:
                remark = case.get("remark", "")
                target = case.get("sub_function", "")
                covered_targets.add(target)

            missing_ids = []
            for tp in test_points:
                if tp.target not in covered_targets and tp.id not in covered_targets:
                    missing_ids.append(tp.id)
            result["missing"] = missing_ids[:10]  # Cap at 10

        return result

    # ── Helpers for Multi-Phase ─────────────────────────

    def _extract_pokb_bindings(self, cases_data: list[dict]) -> list[dict]:
        """Extract POKB bindings embedded within cases_data.

        Some LLM outputs nest pokb_bindings inside a wrapper. Try parsing
        the raw output structure; if not available, extract unique selectors
        from case steps.
        """
        # The cases_data comes from _parse_output, but pokb_bindings is at the
        # top level of parsed output, not inside cases_data. We need to handle
        # this differently — the parsed output is already split.
        # For multi-phase, we extract unique selectors from steps as fallback.
        bindings: list[dict] = []
        seen: set[str] = set()

        for case in cases_data:
            for step in case.get("test_steps", []):
                ps = step.get("primary_selector", "")
                if ps and ps not in seen:
                    seen.add(ps)
                    bindings.append({
                        "page_url": "",
                        "page_name": "",
                        "element_name": step.get("selector_hint", ""),
                        "element_type": step.get("element_type", "other"),
                        "primary_selector": ps,
                        "fallback_selectors": step.get("fallback_selectors", []),
                        "locator_strategy": "auto-extracted",
                    })

        return bindings

    # ── Context Retrieval ───────────────────────────────

    def _retrieve_context(self, module_name: str, max_cases: int) -> str:
        """Retrieve relevant context from the knowledge base."""
        if self._rag_engine is None:
            return ""

        retrieval_k = self._gen_config.get("retrieval_top_k", 8)
        results = self._rag_engine.search_for_generation(
            module_name=module_name,
            top_k=retrieval_k,
        )

        if not results:
            return ""

        lines: list[str] = []
        for i, r in enumerate(results):
            doc_title = r.doc_title or "未知文档"
            lines.append(f"[来源 {i+1}: {doc_title}]\n{r.content}\n")

        return "\n".join(lines)

    # ── Prompt Building (Legacy) ────────────────────────

    def _build_prompt(self, module_name: str, max_cases: int, context: str) -> str:
        """Build the full generation prompt for legacy single-prompt mode.

        Uses the system prompt from case_generation.yaml but constructs
        a legacy-format user prompt with module_name/max_cases/context
        placeholders (backward compatible with pre-v3 template format).
        """
        template = self._load_template("case_generation")
        system = template.get("system", "")

        user_prompt = f"""请根据以下需求文档和上下文，为 **{module_name}** 模块生成测试用例。

## 需求文档上下文
{context}

## 生成要求

### 基本要求
- 模块: {module_name}
- 最大用例数: {max_cases}
- 优先级分布: P0 约15-20%, P1 约35-40%, P2 约30-35%, P3 约5-10%

### 覆盖策略（必须全部体现）
1. **正向流程** (~40%): 核心业务主流程、完整用户旅程
2. **异常/负向** (~30%): 每个必填字段的空值校验、格式校验、权限拦截、重复提交
3. **边界条件** (~20%): 数值/长度/日期边界（min-1, min, max, max+1）、空列表、满页
4. **状态迁移** (~10%): 实体生命周期转换、非法状态拦截

### 可执行性要求
- 每个操作步骤必须包含 action_type、element_type、primary_selector、fallback_selectors
- primary_selector 优先使用: [data-testid] > [aria-label] > button:has-text > input[name] > input[placeholder*]
- data 字段填入具体的、可直接使用的测试数据

### 场景完整性检查
- [ ] 正常加载页面
- [ ] 核心提交流程
- [ ] 每个必填字段为空时的校验
- [ ] 关键字段的格式/长度边界
- [ ] 重复/重复操作的防御
- [ ] 取消/返回操作
- [ ] 空数据状态
- [ ] 操作成功后的反馈

### 输出格式
严格按照 JSON schema 输出，每个 case 包含 scenario_type 和 remark 字段。

## 已有用例参考 (避免重复)
{self._get_existing_cases_summary(module_name)}"""

        return f"{system}\n\n---\n\n{user_prompt}"

    def _load_template(self, name: str) -> dict:
        """Load a prompt template YAML file."""
        template_path = self._prompts_dir / f"{name}.yaml"
        if template_path.exists():
            with open(template_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        return {}

    def _format_requirement_review(self, review: "RequirementReviewResult") -> str:
        """Format a RequirementReviewResult into structured text for prompt injection.

        The output highlights gaps that test point design should address.
        """
        lines = [
            "## 需求评审结果（请在测试点设计中重点关注以下问题）",
            "",
            f"整体评估: {review.overall_assessment}",
            f"是否可就绪设计: {'是' if review.is_ready_for_test_design else '否 — 建议先改进需求再设计测试点'}",
            f"风险等级: {review.risk_level}",
            "",
        ]
        for dim in review.dimensions:
            lines.append(f"### {dim.name} (评分: {dim.score}/5)")
            for issue in dim.issues:
                lines.append(f"- [{issue.severity}] {issue.description}")
                if issue.suggestion:
                    lines.append(f"  建议: {issue.suggestion}")
            lines.append("")
        if review.action_items:
            lines.append("### 建议改进项")
            for i, item in enumerate(review.action_items, 1):
                lines.append(f"{i}. {item}")
            lines.append("")
        return "\n".join(lines)

    def _get_existing_cases_summary(self, module_name: str | list[str]) -> str:
        """Get a summary of existing cases to avoid duplicates.

        Args:
            module_name: Single module name or list of module names.
        """
        if self._case_store is None:
            return "无"
        try:
            names = [module_name] if isinstance(module_name, str) else module_name
            all_cases: list[TestCase] = []
            for name in names:
                all_cases.extend(self._case_store.get_by_module(name))
            if not all_cases:
                return "无"
            lines = [f"- [{c.priority}] {c.test_item}" for c in all_cases[:20]]
            return "\n".join(lines) if lines else "无"
        except Exception:
            return "无"

    # ── LLM Call ────────────────────────────────────────

    def _call_llm(self, prompt: str, max_tokens: int | None = None) -> str:
        """Call the LLM API or return stub output.

        Uses the unified LLMClient which auto-detects available providers.
        Falls back to hardcoded stub cases when no API key is configured.

        Args:
            prompt: The full prompt to send.
            max_tokens: Override for max_tokens_per_call. If None, uses config value.
        """
        from src.ai.llm_client import create_llm_client
        from src.utils.config import get_llm_config

        llm_config = get_llm_config()
        client = create_llm_client(provider=llm_config.get("provider", "auto"))

        system = "你是一个专业的测试工程师。请严格按照JSON格式输出。"
        response = client.chat(
            system=system,
            user=prompt,
            model=llm_config.get("generation_model", "deepseek-v4-pro"),
            temperature=llm_config.get("temperature", {}).get("generation", 0.3),
            max_tokens=max_tokens or llm_config.get("max_tokens_per_call", 4096),
        )

        # If stub marker returned, fall back to hardcoded stub cases
        if '"note": "stub_llm_no_api_key"' in response:
            return self._call_stub_llm(prompt)
        return response

    def _call_stub_llm(self, _prompt: str) -> str:
        """Stub LLM — returns hardcoded sample test cases.

        This follows the self_healing._llm_locate() pattern where the stub
        returns plausible but deterministic output for testing.
        """
        return json.dumps({
            "cases": [
                {
                    "sub_function": "登录-正常流程",
                    "test_item": "正确账号密码登录成功并跳转首页",
                    "priority": "P0",
                    "preconditions": "1. 已有有效测试账号\n2. 处于未登录状态",
                    "test_steps": [
                        {
                            "step": 1,
                            "action": "打开登录页面",
                            "data": "/auth/login",
                            "expected": "显示登录表单，含用户名和密码输入框",
                            "selector_hint": "登录表单",
                            "primary_selector": "form#login-form",
                            "fallback_selectors": ["div.login-container form"],
                            "element_type": "form",
                            "action_type": "navigate"
                        },
                        {
                            "step": 2,
                            "action": "输入用户名",
                            "data": "testuser",
                            "expected": "用户名输入框显示已输入内容",
                            "selector_hint": "用户名输入框",
                            "primary_selector": "input[name='username']",
                            "fallback_selectors": ["input[type='text']", "input[placeholder*='用户']"],
                            "element_type": "input",
                            "action_type": "fill"
                        },
                        {
                            "step": 3,
                            "action": "输入密码",
                            "data": "password123",
                            "expected": "密码输入框显示掩码字符",
                            "selector_hint": "密码输入框",
                            "primary_selector": "input[name='password']",
                            "fallback_selectors": ["input[type='password']"],
                            "element_type": "input",
                            "action_type": "fill"
                        },
                        {
                            "step": 4,
                            "action": "点击登录按钮",
                            "data": "",
                            "expected": "页面跳转到首页或仪表盘",
                            "selector_hint": "登录按钮",
                            "primary_selector": "button[type='submit']",
                            "fallback_selectors": ["button:has-text('登录')"],
                            "element_type": "button",
                            "action_type": "click"
                        },
                    ],
                    "expected_result": "页面跳转到首页，显示用户信息",
                    "module_path": "智能体自动化测试平台/登录模块/账号密码登录",
                },
                {
                    "sub_function": "登录-异常流程",
                    "test_item": "错误密码登录失败并显示提示",
                    "priority": "P1",
                    "preconditions": "1. 已有有效测试账号\n2. 处于未登录状态",
                    "test_steps": [
                        {
                            "step": 1,
                            "action": "打开登录页面",
                            "data": "/auth/login",
                            "expected": "显示登录表单",
                            "selector_hint": "登录表单",
                            "primary_selector": "form#login-form",
                            "fallback_selectors": ["div.login-container form"],
                            "element_type": "form",
                            "action_type": "navigate"
                        },
                        {
                            "step": 2,
                            "action": "输入用户名",
                            "data": "testuser",
                            "expected": "用户名已填入",
                            "selector_hint": "用户名输入框",
                            "primary_selector": "input[name='username']",
                            "fallback_selectors": ["input[type='text']"],
                            "element_type": "input",
                            "action_type": "fill"
                        },
                        {
                            "step": 3,
                            "action": "输入错误密码",
                            "data": "wrongpassword",
                            "expected": "密码已填入",
                            "selector_hint": "密码输入框",
                            "primary_selector": "input[name='password']",
                            "fallback_selectors": ["input[type='password']"],
                            "element_type": "input",
                            "action_type": "fill"
                        },
                        {
                            "step": 4,
                            "action": "点击登录按钮",
                            "data": "",
                            "expected": "显示错误提示：用户名或密码错误",
                            "selector_hint": "登录按钮",
                            "primary_selector": "button[type='submit']",
                            "fallback_selectors": ["button:has-text('登录')"],
                            "element_type": "button",
                            "action_type": "click"
                        },
                    ],
                    "expected_result": "停留在登录页，显示错误提示信息",
                    "module_path": "智能体自动化测试平台/登录模块/账号密码登录",
                },
                {
                    "sub_function": "登录-表单验证",
                    "test_item": "空用户名提交时显示验证提示",
                    "priority": "P2",
                    "preconditions": "处于未登录状态",
                    "test_steps": [
                        {
                            "step": 1,
                            "action": "打开登录页面",
                            "data": "/auth/login",
                            "expected": "显示登录表单",
                            "selector_hint": "登录表单",
                            "primary_selector": "form#login-form",
                            "fallback_selectors": ["div.login-container form"],
                            "element_type": "form",
                            "action_type": "navigate"
                        },
                        {
                            "step": 2,
                            "action": "保持用户名为空，输入密码",
                            "data": "password123",
                            "expected": "密码已填入，用户名为空",
                            "selector_hint": "密码输入框",
                            "primary_selector": "input[name='password']",
                            "fallback_selectors": ["input[type='password']"],
                            "element_type": "input",
                            "action_type": "fill"
                        },
                        {
                            "step": 3,
                            "action": "点击登录按钮",
                            "data": "",
                            "expected": "显示用户名不能为空的验证提示",
                            "selector_hint": "登录按钮",
                            "primary_selector": "button[type='submit']",
                            "fallback_selectors": ["button:has-text('登录')"],
                            "element_type": "button",
                            "action_type": "click"
                        },
                    ],
                    "expected_result": "页面不跳转，显示表单验证错误",
                    "module_path": "智能体自动化测试平台/登录模块/表单验证",
                },
            ],
            "pokb_bindings": [
                {
                    "page_url": "/auth/login",
                    "page_name": "登录页",
                    "element_name": "用户名输入框",
                    "element_type": "input",
                    "primary_selector": "input[name='username']",
                    "fallback_selectors": ["input[type='text']", "input[placeholder*='用户']"],
                    "locator_strategy": "name > type > placeholder"
                },
                {
                    "page_url": "/auth/login",
                    "page_name": "登录页",
                    "element_name": "密码输入框",
                    "element_type": "input",
                    "primary_selector": "input[name='password']",
                    "fallback_selectors": ["input[type='password']"],
                    "locator_strategy": "name > type"
                },
                {
                    "page_url": "/auth/login",
                    "page_name": "登录页",
                    "element_name": "登录按钮",
                    "element_type": "button",
                    "primary_selector": "button[type='submit']",
                    "fallback_selectors": ["button:has-text('登录')"],
                    "locator_strategy": "type > text"
                },
            ],
        }, ensure_ascii=False)

    # ── Output Parsing ──────────────────────────────────

    def _parse_output(self, raw: str) -> dict:
        """Parse LLM JSON output, handling common formatting issues."""
        # Try direct JSON parse
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass

        # Try extracting from markdown code block
        code_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', raw, re.DOTALL)
        if code_match:
            try:
                return json.loads(code_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try finding JSON object in text
        json_match = re.search(r'\{[\s\S]*\}', raw)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        return {"cases": [], "pokb_bindings": []}

    # ── Persistence ─────────────────────────────────────

    def _save_cases(self, cases_data: list[dict], module_name: str,
                    project_name: str = "") -> list[str]:
        """Save generated test cases to CaseStore.

        Args:
            cases_data: List of case dicts from LLM output.
            module_name: Module name for filtering and module_path fallback.
            project_name: Optional project name to prepend to module_path
                (e.g., "示例平台" → "示例平台/编辑设备名称").

        Returns:
            List of generated case IDs.
        """
        source_type = self._gen_config.get("default_source_type", "AI生成")
        review_status = self._gen_config.get("default_review_status", "待评审")
        case_ids: list[str] = []

        for case_data in cases_data:
            if not self._validate_case(case_data):
                continue

            # Build TestStep list
            steps_data = case_data.get("test_steps", [])
            steps = []
            for s in steps_data:
                # Parse fallback_selectors — may be a JSON string or already a list
                fb_raw = s.get("fallback_selectors", "")
                if isinstance(fb_raw, list):
                    fb_str = json.dumps(fb_raw, ensure_ascii=False)
                elif isinstance(fb_raw, str) and fb_raw.strip():
                    fb_str = fb_raw  # Already a JSON string
                else:
                    fb_str = ""

                steps.append(TestStep(
                    step=s.get("step", len(steps) + 1),
                    action=s.get("action", ""),
                    data=s.get("data", ""),
                    expected=s.get("expected", ""),
                    selector_hint=s.get("selector_hint", ""),
                    primary_selector=s.get("primary_selector", ""),
                    fallback_selectors=fb_str,
                    element_type=s.get("element_type", ""),
                    action_type=s.get("action_type", ""),
                ))

            # ── Post-parse: auto-populate empty selector_hint / primary_selector ──
            # LLMs may leave these empty despite prompt requirements.
            # Fill them programmatically so execution has something to work with.
            for i, s in enumerate(steps_data):
                step_obj = steps[i] if i < len(steps) else None
                if step_obj is None:
                    continue
                # Auto-fill selector_hint from action text
                if not step_obj.selector_hint.strip():
                    from src.drivers.web_driver import WebTestRunner
                    hint = WebTestRunner._infer_element_name(step_obj.action)
                    if hint:
                        step_obj.selector_hint = hint
                # Auto-fill primary_selector from selector_hint
                if not step_obj.primary_selector.strip() and step_obj.selector_hint:
                    import re as _re
                    clean = step_obj.selector_hint
                    clean = _re.sub(r'["“”‘’「」『』]', '', clean).strip()
                    for sfx in ['按钮', '输入框', '下拉框', '搜索框', '链接', '图标',
                                 '复选框', '单选框', '文本框', '选择框', '菜单']:
                        if clean.endswith(sfx):
                            clean = clean[:-len(sfx)].strip()
                            break
                    if clean:
                        etype = step_obj.element_type or 'button'
                        tag_map = {
                            'button': 'button', 'input': 'input',
                            'select': '.ant-select', 'link': 'a',
                            'checkbox': 'input[type="checkbox"]',
                        }
                        tag = tag_map.get(etype, 'button')
                        step_obj.primary_selector = f'{tag}:has-text("{clean}")'

            # Build module_path with optional project prefix
            raw_module_path = case_data.get("module_path", module_name)
            if project_name:
                module_path = f"{project_name}/{raw_module_path}"
            else:
                module_path = raw_module_path

            case = TestCase(
                sub_function=case_data.get("sub_function", ""),
                test_item=case_data.get("test_item", ""),
                priority=case_data.get("priority", "P2"),
                preconditions=case_data.get("preconditions", ""),
                test_steps=steps,
                expected_result=case_data.get("expected_result", ""),
                module_path=module_path,
                case_type="功能测试",
                source_type=source_type,
                review_status=review_status,
                remark=case_data.get("remark", ""),
                scenario_type=case_data.get("scenario_type", ""),
                target_url=case_data.get("target_url", ""),
            )

            try:
                case_id = self._case_store.insert(case)
                case_ids.append(case_id)
            except Exception as e:
                print(f"[CaseGenerationAgent] Failed to insert case: {e}")
                continue

        return case_ids

    def _save_pokb_bindings(self, bindings: list[dict], _module_name: str) -> list[str]:
        """Save POKB selector bindings.

        Args:
            bindings: List of POKB binding dicts from LLM output.
            _module_name: Module name (for future scoping).

        Returns:
            List of generated PO IDs.
        """
        if not self._pokb:
            return []

        pokb_ids: list[str] = []
        for binding in bindings:
            try:
                po_id = self._pokb.insert(
                    page_url=binding.get("page_url", ""),
                    page_name=binding.get("page_name", ""),
                    element_name=binding.get("element_name", ""),
                    element_type=binding.get("element_type", "other"),
                    primary_selector=binding.get("primary_selector", ""),
                    fallback_selectors=binding.get("fallback_selectors", []),
                    locator_strategy=binding.get("locator_strategy", ""),
                    bound_case_ids=[],
                    source="AI生成",
                )
                pokb_ids.append(po_id)
            except Exception as e:
                print(f"[CaseGenerationAgent] Failed to insert POKB binding: {e}")
                continue

        return pokb_ids

    def _validate_case(self, case_data: dict) -> bool:
        """Validate that a generated case has all required fields."""
        required = ["sub_function", "test_item", "priority", "expected_result"]
        for field in required:
            if not case_data.get(field):
                return False
        # Must have at least one step
        if not case_data.get("test_steps"):
            return False
        return True

    # ── Regenerate ───────────────────────────────────────

    def regenerate_case(
        self,
        case_id: str,
        direction: str,
        project_name: str = "",
    ) -> GenerationResult:
        """Regenerate a single test case based on user feedback.

        Reads the existing case, builds a focused prompt incorporating the
        user's direction, generates a new version via LLM, soft-deletes the
        old case, and saves the new one with review_status="待评审".

        Args:
            case_id: The case ID to regenerate.
            direction: User's modification direction (e.g., "增加边界校验").
            project_name: Optional project name prefix for module_path.

        Returns:
            GenerationResult with the new case ID, or error status.
        """
        result = GenerationResult()

        # Read old case
        old_case = self._case_store.get(case_id)
        if old_case is None:
            result.status = "error"
            result.error = f"Case not found: {case_id}"
            return result

        # Build regeneration prompt
        module_name = old_case.module_path or old_case.sub_function
        old_steps_text = json.dumps(
            [
                {
                    "step": s.step,
                    "action": s.action,
                    "data": s.data,
                    "expected": s.expected,
                }
                for s in old_case.test_steps
            ],
            ensure_ascii=False,
            indent=2,
        ) if old_case.test_steps else "[]"

        prompt = f"""你是一个专业的测试工程师。请根据以下信息重新生成一条测试用例。

## 原始用例

- **用例编号**: {case_id}
- **测试项**: {old_case.test_item}
- **模块**: {module_name}
- **优先级**: {old_case.priority}
- **前置条件**: {old_case.preconditions}
- **测试步骤**: {old_steps_text}
- **预期结果**: {old_case.expected_result}

## 修改方向

{direction}

## 输出要求

请输出一条完整的测试用例，JSON 格式：

```json
{{
    "test_item": "修改后的测试项",
    "sub_function": "{old_case.sub_function}",
    "priority": "{old_case.priority}",
    "preconditions": "更完整的前置条件",
    "test_steps": [
        {{"step": 1, "action": "操作描述", "data": "", "expected": "预期"}}
    ],
    "expected_result": "最终预期结果",
    "module_path": "{module_name}",
    "remark": "基于原用例 {case_id} 重新生成: {direction[:50]}"
}}
```

只输出 JSON，不要多余文字。"""

        # Generate
        raw_output = self._call_llm(prompt, max_tokens=2048)
        case_data = self._parse_single_case(raw_output)

        if not case_data:
            result.status = "error"
            result.error = "Failed to parse regenerated case from LLM output"
            result.raw_output = raw_output
            return result

        # Soft-delete old case
        self._case_store.delete(case_id)

        # Save new case
        case_data["review_status"] = "待评审"
        new_ids = self._save_cases([case_data], module_name, project_name=project_name)

        if new_ids:
            result.case_ids = new_ids
            result.raw_output = raw_output
        else:
            result.status = "partial"
            result.error = "New case saved but validation warnings present"
            result.raw_output = raw_output

        return result

    def _parse_single_case(self, raw: str) -> dict | None:
        """Parse a single test case from LLM JSON output.

        Args:
            raw: Raw LLM output, possibly wrapped in ```json fences.

        Returns:
            Parsed case dict, or None on failure.
        """
        json_str = raw.strip()
        fence_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', raw, re.DOTALL)
        if fence_match:
            json_str = fence_match.group(1).strip()
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            return None
