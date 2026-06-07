"""Requirement Review Agent — analyses requirement readiness before test design.

Flow:
  1. Fetch URLs (if provided) to gather multi-source requirement content
  2. Retrieve requirement context from RAG (or use explicit text)
  3. Build prompt using requirement_review.yaml template
  4. Call LLM (haiku/review_model) for 3-dimension analysis
  5. Parse JSON output into RequirementReviewResult
  6. Display format_markdown() for human review
  7. User may respond with UserReviewResponse (optional feedback)
  8. Output optionally feeds into CaseGenerationAgent.generate()

The output can optionally feed into CaseGenerationAgent.generate()
to guide test point design toward requirement gaps.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import json
import logging
import re
import yaml

import httpx

from src.knowledge.rag_engine import RAGEngine
from src.utils.config import get_prompt_templates_dir

logger = logging.getLogger(__name__)


def _split_modules(module_name: str) -> list[str]:
    """Split a comma/semicolon-separated module string into a list.

    Examples:
        "登录模块" → ["登录模块"]
        "设备管理, 订单管理" → ["设备管理", "订单管理"]
        "设备管理；订单管理；用户管理" → ["设备管理", "订单管理", "用户管理"]
    """
    if not module_name or not module_name.strip():
        return []
    parts = re.split(r"[,;，；]+", module_name)
    return [p.strip() for p in parts if p.strip()]


@dataclass
class ReviewIssue:
    """A single issue found during requirement review."""

    severity: str = ""       # "严重" | "重要" | "建议"
    description: str = ""
    suggestion: str = ""


@dataclass
class DimensionAssessment:
    """Assessment for one review dimension."""

    name: str = ""           # "功能性" | "可测性" | "用户体验"
    score: int = 3           # 1-5
    strengths: list[str] = field(default_factory=list)
    issues: list[ReviewIssue] = field(default_factory=list)


@dataclass
class IssueReply:
    """User's reply to a specific review issue.

    Used in UserReviewResponse to capture how the user wants to handle
    each issue raised during requirement review.
    """

    dimension_name: str = ""       # e.g. "功能性", "可测性", "用户体验"
    severity: str = ""             # "严重" | "重要" | "建议"
    issue_description: str = ""    # The issue text from the review
    user_reply: str = ""           # User's free-text response
    action: str = ""               # "acknowledged" | "dismissed" | "will_fix" | "already_fixed"


@dataclass
class UserReviewResponse:
    """User's overall response to a requirement review.

    Captures general feedback and per-issue replies. Can be passed to
    CaseGenerationAgent to guide test point design with user intent.

    Usage:
        response = UserReviewResponse(
            module_name="登录模块",
            general_feedback="异常流程暂时不考虑，先做正向",
            issue_replies=[
                IssueReply(
                    dimension_name="可测性",
                    severity="严重",
                    issue_description="验收标准多为定性描述",
                    user_reply="这些我们会在下一版补充",
                    action="acknowledged",
                ),
            ],
        )
        prompt_context = response.format_for_prompt()
    """

    module_name: str = ""
    general_feedback: str = ""
    issue_replies: list[IssueReply] = field(default_factory=list)

    def format_for_prompt(self) -> str:
        """Format user responses as LLM prompt context.

        Returns a structured text block that tells the LLM how to adjust
        test point design based on user feedback.
        """
        if not self.general_feedback and not self.issue_replies:
            return ""

        lines = [
            "## 用户对需求评审的反馈（请在测试点设计中体现以下偏好）",
            "",
        ]

        if self.general_feedback:
            lines.append(f"### 总体反馈")
            lines.append(self.general_feedback)
            lines.append("")

        if self.issue_replies:
            lines.append("### 对具体问题的回复")
            lines.append("")
            lines.append("| 维度 | 严重度 | 问题 | 用户回复 | 处理方式 |")
            lines.append("|------|--------|------|----------|----------|")
            action_labels = {
                "acknowledged": "已知悉（需覆盖）",
                "dismissed": "不认可（可忽略）",
                "will_fix": "将修复（暂按现状测）",
                "already_fixed": "已修复（按修复后测）",
            }
            for r in self.issue_replies:
                action_label = action_labels.get(r.action, r.action)
                lines.append(
                    f"| {r.dimension_name} | {r.severity} "
                    f"| {r.issue_description[:80]} "
                    f"| {r.user_reply[:80]} "
                    f"| {action_label} |"
                )
            lines.append("")

        lines.append("**说明**: 上述反馈反映了用户对需求评审结果的真实态度。")
        lines.append("- 标记为「不认可」的问题应被忽略，无需为此设计额外测试点")
        lines.append("- 标记为「已修复」的问题应按修复后的行为设计测试点")
        lines.append("- 标记为「已知悉」的问题仍需覆盖，但用户已知风险")
        lines.append("- 标记为「将修复」的问题暂按当前行为测试，修完后再补测")
        lines.append("")

        return "\n".join(lines)

    @classmethod
    def from_compact(cls, module_name: str, general_feedback: str,
                     acknowledged_severities: list[str] | None = None) -> "UserReviewResponse":
        """Create a compact response from a simple UI form.

        This is used when the UI collects general feedback + severity checkboxes
        rather than per-issue replies.

        Args:
            module_name: Module name.
            general_feedback: Free-text overall feedback.
            acknowledged_severities: List of severity levels the user wants
                to prioritize (e.g. ["严重", "重要"]).

        Returns:
            UserReviewResponse with inferred issue_replies.
        """
        response = cls(
            module_name=module_name,
            general_feedback=general_feedback,
        )
        if acknowledged_severities:
            for sev in acknowledged_severities:
                response.issue_replies.append(IssueReply(
                    severity=sev,
                    user_reply=f"用户标记 {sev} 级别问题需优先关注",
                    action="acknowledged",
                ))
        return response


@dataclass
class RequirementReviewResult:
    """Complete requirement review output."""

    module_name: str = ""
    overall_assessment: str = ""
    is_ready_for_test_design: bool = False
    risk_level: str = "中"   # "低" | "中" | "高"
    dimensions: list[DimensionAssessment] = field(default_factory=list)
    action_items: list[str] = field(default_factory=list)
    raw_output: str = ""
    error: str = ""
    extracted_modules: list[str] = field(default_factory=list)

    def format_markdown(self) -> str:
        """Render review result as formatted Markdown for display.

        When raw_output is already in the new Markdown format (starts with
        a level-1 heading), returns it directly. Otherwise falls back to
        the dimension-based formatting for legacy JSON-parsed results.
        """
        # Passthrough: new prompt format produces ready-to-display Markdown
        if self.raw_output and re.match(r'^#\s+', self.raw_output):
            md = self.raw_output
            # Inject module name into the title line
            if self.module_name:
                md = re.sub(
                    r'^#\s+需求评审报告',
                    f'# 需求评审报告 — {self.module_name}',
                    md,
                )
            return md

        # Legacy formatting from parsed dimensions
        lines = [
            f"# 需求评审报告 — {self.module_name}",
            "",
            "## 整体评估",
            "",
            self.overall_assessment or "（无）",
            "",
            f"| 指标 | 结果 |",
            f"|------|------|",
            f"| 是否可就绪测试设计 | {'✅ 是' if self.is_ready_for_test_design else '❌ 否'} |",
            f"| 风险等级 | **{self.risk_level}** |",
            "",
            "---",
            "",
        ]

        for dim in self.dimensions:
            lines.append(f"## {dim.name} (评分: {dim.score}/5)")
            lines.append("")

            if dim.strengths:
                lines.append("### ✅ 优势")
                for s in dim.strengths:
                    lines.append(f"- {s}")
                lines.append("")

            if dim.issues:
                lines.append("### ⚠️ 问题")
                lines.append("")
                lines.append("| 严重度 | 问题描述 | 改进建议 |")
                lines.append("|--------|----------|----------|")
                for issue in dim.issues:
                    severity_icon = {"严重": "🔴", "重要": "🟡", "建议": "🟢"}.get(issue.severity, "⚪")
                    lines.append(
                        f"| {severity_icon} {issue.severity} "
                        f"| {issue.description} "
                        f"| {issue.suggestion} |"
                    )
                lines.append("")

        if self.action_items:
            lines.append("---")
            lines.append("")
            lines.append("## 📋 建议改进项（按优先级）")
            lines.append("")
            for i, item in enumerate(self.action_items, 1):
                lines.append(f"{i}. {item}")
            lines.append("")

        return "\n".join(lines)


class RequirementReviewAgent:
    """Review requirement documents from testing and user perspectives.

    Analyses requirements across 3 dimensions:
      - 功能性 (Functionality): completeness, logical rigor, exception coverage
      - 可测性 (Testability): case designability, path clarity, measurable acceptance
      - 用户体验 (User Experience): flow fluency, interaction reasonability, error friendliness

    Usage:
        agent = RequirementReviewAgent(rag_engine=rag)
        result = agent.review(module_name="登录模块")
        print(result.format_markdown())
    """

    def __init__(self, rag_engine: Optional[RAGEngine] = None):
        self._rag_engine = rag_engine
        self._prompts_dir = get_prompt_templates_dir()

    # ── Public API ──────────────────────────────────────

    def review(
        self,
        module_name: str,
        requirement_text: Optional[str] = None,
        urls: Optional[list[str]] = None,
    ) -> RequirementReviewResult:
        """Review a requirement document.

        Args:
            module_name: Module name for context retrieval.
            requirement_text: Explicit text (skips RAG if provided).
            urls: Optional list of URLs to fetch as additional requirement sources.
                Each URL is fetched, content extracted, and merged with other sources.

        Returns:
            RequirementReviewResult with dimension assessments.
        """
        try:
            context = requirement_text or self._retrieve_context(module_name)

            # Fetch URL content if provided
            url_content = self._fetch_urls(urls) if urls else ""

            # Merge all sources, filtering out URL-only error blocks
            combined = []
            if url_content:
                # Only count URL content if at least one URL succeeded
                url_blocks = url_content.split("\n\n---\n\n")
                has_valid = any(
                    "获取失败" not in b and "请求超时" not in b and "请求失败" not in b
                    for b in url_blocks
                )
                if has_valid:
                    combined.append(url_content)
            if context and context.strip():
                combined.append(context)

            if not combined:
                return RequirementReviewResult(
                    module_name=module_name,
                    overall_assessment="未找到需求文档内容，无法进行评审。请先导入相关需求文档到知识库，或手动输入需求文本，或提供URL链接。",
                    is_ready_for_test_design=False,
                    risk_level="高",
                    error="No requirement context available",
                )

            merged_context = "\n\n".join(combined)

            prompt = self._build_prompt(module_name, merged_context, prototype_urls=urls)
            max_tokens = 16384
            raw_output = self._call_llm(prompt, max_tokens=max_tokens)

            return self._parse_result(raw_output, module_name)

        except Exception as e:
            return RequirementReviewResult(
                module_name=module_name,
                overall_assessment=f"评审过程异常: {e}",
                is_ready_for_test_design=False,
                risk_level="高",
                error=str(e),
            )

    # ── Context Retrieval ───────────────────────────────

    def _retrieve_context(self, module_name: str) -> str:
        """Retrieve requirement context from RAG.

        Supports comma/semicolon-separated multiple module names —
        searches for each one independently and merges results.
        """
        if self._rag_engine is None:
            return ""

        modules = _split_modules(module_name)

        try:
            seen: set[str] = set()
            lines: list[str] = []

            for mod in modules:
                results = self._rag_engine.search_for_generation(
                    module_name=mod,
                    top_k=8,
                )
                if not results:
                    continue

                for r in results:
                    key = r.doc_title + r.content[:80]
                    if key in seen:
                        continue
                    seen.add(key)
                    doc_title = r.doc_title or "未知文档"
                    lines.append(f"[来源: {doc_title} | 模块: {mod}]\n{r.content}\n")

            return "\n".join(lines) if lines else ""
        except Exception:
            return ""

    def _fetch_urls(self, urls: list[str]) -> str:
        """Fetch and extract text content from a list of URLs.

        Each URL is fetched with a 30s timeout. HTML content is
        stripped of tags with structure preserved. Content is limited
        to 20K chars per URL. Failures are noted but do not block
        other URLs.

        For SPA pages (very short extracted content), a warning note
        is added explaining the limitation.

        For modao.cc prototype URLs, a specific warning is emitted
        explaining that SPA prototypes cannot be read via HTTP fetch
        and suggesting alternatives.
        """
        if not urls:
            return ""

        blocks: list[str] = []
        modao_count = 0
        spa_count = 0

        for url in urls:
            url_stripped = url.strip()

            # ── modao.cc / SPA: use browser rendering ──
            if self._is_modao_url(url_stripped):
                modao_count += 1
                try:
                    from src.utils.spa_fetcher import spa_fetcher

                    rendered_html = spa_fetcher.fetch(url_stripped)
                    if rendered_html:
                        text = self._strip_html(rendered_html)
                        stripped_len = len(text)
                        if stripped_len < 200:
                            text += (
                                "\n\n⚠️ [渲染内容较少] 浏览器成功渲染了页面，但提取到的"
                                f"文本内容仅 {stripped_len} 字符。该原型可能需要登录才能查看"
                                "完整内容，或页面以 Canvas/图片为主。建议补充文字描述。"
                            )
                        # Limit per URL
                        if len(text) > 20000:
                            text = text[:20000] + "\n\n[... 内容已截断，原文超过20000字符 ...]"
                        blocks.append(f"[URL来源: {url_stripped}]\n\n{text}")
                        continue
                    # Browser rendering failed — fall through to warning
                except Exception:
                    pass  # SPAFetcher unavailable or browser crashed

                blocks.append(
                    f"[URL来源: {url} — ⚠️ 墨刀原型渲染失败]\n\n"
                    "已尝试通过浏览器渲染该页面但未能成功。"
                    "可能原因：原型需要登录、链接已失效、或 Playwright 浏览器未安装。\n\n"
                    "**请改用以下方式提供需求内容：**\n"
                    "1. 📎 上传文件 — 将原型导出为PDF/图片后上传\n"
                    "2. ✏️ 手动粘贴 — 将原型中的页面结构、字段、交互逻辑以文字描述\n"
                    "3. 🔗 接口文档 — 如果有Swagger/API文档链接，可以直接使用\n\n"
                    f"原型链接: {url_stripped}\n"
                )
                continue

            try:
                response = httpx.get(
                    url_stripped,
                    timeout=30.0,
                    follow_redirects=True,
                    headers={
                        "User-Agent": (
                            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) "
                            "Chrome/125.0.0.0 Safari/537.36"
                        ),
                    },
                )
                response.raise_for_status()

                content_type = response.headers.get("content-type", "").lower()
                text: str

                if "text/html" in content_type:
                    text = self._strip_html(response.text)
                    # Detect SPA shells: very little content after stripping
                    stripped_len = len(text)
                    if stripped_len < 500:
                        spa_count += 1
                        text += (
                            "\n\n⚠️ [SPA检测] 提取到的页面文本内容较少（{}字符），"
                            "该页面可能是单页应用（SPA），实际内容由JavaScript动态渲染。"
                            "以下分析基于有限的静态文本提取，可能严重不完整。"
                            "建议同时提供需求文档或手动粘贴页面内容。"
                        ).format(stripped_len)
                elif "application/json" in content_type:
                    try:
                        text = json.dumps(response.json(), ensure_ascii=False, indent=2)
                    except (json.JSONDecodeError, ValueError):
                        text = response.text
                else:
                    text = response.text

                # Limit per URL
                if len(text) > 20000:
                    text = text[:20000] + "\n\n[... 内容已截断，原文超过20000字符 ...]"

                blocks.append(f"[URL来源: {url}]\n{text}")

            except httpx.HTTPStatusError as e:
                blocks.append(f"[URL来源: {url} — HTTP {e.response.status_code} 获取失败]")
            except httpx.TimeoutException:
                blocks.append(f"[URL来源: {url} — 请求超时（30秒）]")
            except httpx.RequestError as e:
                blocks.append(f"[URL来源: {url} — 请求失败: {e}]")
            except Exception as e:
                blocks.append(f"[URL来源: {url} — 获取失败: {e}]")

        return "\n\n---\n\n".join(blocks)

    @staticmethod
    def _is_modao_url(url: str) -> bool:
        """Check if a URL is a modao.cc prototype link."""
        return "modao.cc/proto/" in url or "modao.cc/app/" in url

    @staticmethod
    def _url_content_is_usable(url_results: str) -> bool:
        """Check if URL-fetched content has any usable substance.

        Returns False if all URLs were modao.cc / SPA warnings with no
        actual content. Used by the UI layer to decide whether to block
        generation or warn the user.
        """
        if not url_results:
            return False
        # Remove known warning/error blocks and check if anything remains
        cleaned = url_results
        cleaned = re.sub(r'\[URL来源:.*?— ⚠️ 墨刀原型链接无法直接读取\].*?(?=\[URL|\Z)', '', cleaned, flags=re.DOTALL)
        cleaned = re.sub(r'\[URL来源:.*?— HTTP \d+ 获取失败\]', '', cleaned)
        cleaned = re.sub(r'\[URL来源:.*?— 请求超时.*?\]', '', cleaned)
        cleaned = re.sub(r'\[URL来源:.*?— 请求失败:.*?\]', '', cleaned)
        cleaned = re.sub(r'\[URL来源:.*?— 获取失败:.*?\]', '', cleaned)
        cleaned = cleaned.replace('---', '').strip()
        # If less than 200 chars of real content remain, it's useless
        return len(cleaned) >= 200

    @staticmethod
    def _strip_html(html_text: str) -> str:
        """Strip HTML tags and extract readable text with structure preserved.

        Converts semantic HTML elements to Markdown-like plain text:
        - <title> → [页面标题: ...]
        - <h1>-<h6> → markdown heading levels
        - <li> → "- " bullets
        - <img alt="..."> → [图: ...]
        - <meta name="description"> → [页面描述: ...]
        - <details>/<summary> → expandable sections
        - Removes <script>, <style>, <nav>, <footer>
        """
        # Extract metadata before stripping
        title_match = re.search(r'<title[^>]*>([\s\S]*?)</title>', html_text, re.IGNORECASE)
        meta_desc = re.search(
            r'<meta\s+[^>]*name=["\']description["\'][^>]*content=["\']([^"\']*)["\']',
            html_text, re.IGNORECASE,
        )

        # Remove scripts, styles, nav, footer (non-content)
        for tag in ('script', 'style', 'nav', 'footer', 'svg', 'noscript'):
            html_text = re.sub(
                rf'<{tag}[^>]*>[\s\S]*?</{tag}>', '', html_text, flags=re.IGNORECASE
            )

        # Convert headings to Markdown-style
        for level in range(6, 0, -1):
            html_text = re.sub(
                rf'<h{level}[^>]*>([\s\S]*?)</h{level}>',
                rf'\n\n{"#" * level} \1\n',
                html_text, flags=re.IGNORECASE,
            )

        # Convert list items to bullet points
        html_text = re.sub(
            r'<li[^>]*>([\s\S]*?)</li>',
            r'\n- \1',
            html_text, flags=re.IGNORECASE,
        )

        # Preserve image alt text
        html_text = re.sub(
            r'<img[^>]*alt=["\']([^"\']*)["\'][^>]*>',
            r'[图: \1]',
            html_text, flags=re.IGNORECASE,
        )

        # Handle details/summary (expandable sections)
        html_text = re.sub(
            r'<summary[^>]*>([\s\S]*?)</summary>',
            r'\n▶ \1\n',
            html_text, flags=re.IGNORECASE,
        )
        html_text = re.sub(r'</?details[^>]*>', '\n', html_text, flags=re.IGNORECASE)

        # Replace block-level tags with newlines
        html_text = re.sub(
            r'</?(div|p|tr|br|hr|section|article|header|main|form|table|ul|ol|dl|blockquote|pre|figure)[^>]*>',
            '\n', html_text, flags=re.IGNORECASE,
        )

        # Remove remaining HTML tags
        html_text = re.sub(r'<[^>]+>', '', html_text)

        # Decode common HTML entities
        html_text = html_text.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>')
        html_text = html_text.replace('&quot;', '"').replace('&#39;', "'").replace('&nbsp;', ' ')
        html_text = html_text.replace('&mdash;', '—').replace('&ndash;', '–')
        html_text = html_text.replace('&hellip;', '…').replace('&lsquo;', "'").replace('&rsquo;', "'")

        # Collapse whitespace
        html_text = re.sub(r'[ \t]+', ' ', html_text)
        html_text = re.sub(r'\n{3,}', '\n\n', html_text)
        html_text = html_text.strip()

        # Prepend metadata
        parts: list[str] = []
        if title_match:
            parts.append(f"[页面标题: {title_match.group(1).strip()}]")
        if meta_desc:
            parts.append(f"[页面描述: {meta_desc.group(1).strip()}]")
        if parts:
            parts.append("")
        parts.append(html_text)

        return "\n".join(parts)

    # ── Prompt Building ─────────────────────────────────

    def _build_prompt(self, module_name: str, context: str, prototype_urls: list[str] | None = None) -> str:
        """Build the review prompt from template.

        Formats comma-separated module names as a human-readable list:
        single module → "登录模块"
        multiple → "登录模块、订单管理、用户管理"
        """
        template = self._load_template("requirement_review")
        system = template.get("system", "")
        user_template = template.get("user_prompt_template", "")

        modules = _split_modules(module_name)
        display_name = "、".join(modules) if modules else module_name

        # Format prototype URLs for the prompt
        if prototype_urls:
            proto_text = "\n".join(f"- {u}" for u in prototype_urls)
        else:
            proto_text = "（无）"

        user_prompt = user_template.format(
            module_name=display_name,
            context=context,
            prototype_URL=proto_text,
        )

        return f"{system}\n\n---\n\n{user_prompt}"

    def _load_template(self, name: str) -> dict:
        """Load a prompt template YAML file."""
        template_path = self._prompts_dir / f"{name}.yaml"
        if template_path.exists():
            with open(template_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        return {}

    # ── LLM Call ────────────────────────────────────────

    def _call_llm(self, prompt: str, max_tokens: int = 16384) -> str:
        """Call LLM with review_model (haiku) or return stub output."""
        from src.ai.llm_client import create_llm_client
        from src.utils.config import get_llm_config

        llm_config = get_llm_config()
        client = create_llm_client(provider=llm_config.get("provider", "auto"))

        system = "你是一个专业的需求评审专家。请严格按照JSON格式输出。"
        response = client.chat(
            system=system,
            user=prompt,
            model=llm_config.get("review_model", "deepseek-v4-pro"),
            temperature=llm_config.get("temperature", {}).get("review", 0.3),
            max_tokens=max_tokens,
        )

        if '"note": "stub_llm_no_api_key"' in response:
            return self._call_stub_llm(prompt)
        return response

    def _call_stub_llm(self, _prompt: str) -> str:
        """Stub LLM — returns hardcoded review output in Markdown format."""
        return """# 需求评审报告

## 整体评估

需求文档基本完整，涵盖了核心业务流程。但缺少异常场景和边界条件的明确定义，验收标准部分需要更具体的量化指标。建议补充后再进行测试设计。

## 结论总览

| 级别 | 数量 |
|------|------|
| 🔴 致命问题 | 0 |
| 🟡 高风险问题 | 3 |
| 🟢 优化建议 | 2 |

## 🔴 致命问题

（未发现致命问题）

## 🟡 高风险问题

### 缺少异常场景定义

- **文档位置**: 需求文档 / 核心业务流程
- **问题描述**: 未定义网络超时、服务端错误、并发冲突等异常场景的处理方式。开发可能自行决定异常处理策略，测试无法验证异常路径的预期行为。
- **影响范围**: 所有核心业务流程（创建、修改、查询、删除）的异常路径和容错能力
- **改进建议**: 为每个核心操作补充异常场景表，明确列出：异常类型（网络超时/服务端500/数据冲突）、触发条件、预期前端行为（提示文案/重试按钮/回滚）、预期后端行为（事务回滚/重试策略/告警）

### 字段校验规则不完整

- **文档位置**: 需求文档 / 字段定义
- **问题描述**: 各输入字段缺少类型、长度、格式、必填/选填、默认值、唯一性约束的完整定义。例如未说明用户名是否允许特殊字符、手机号格式是国内还是国际。
- **影响范围**: 所有表单输入模块的前端校验、后端校验、数据库约束
- **改进建议**: 建立字段属性表，每个字段包含：字段名、类型(string/int/datetime)、长度范围、格式正则、必填/选填、默认值、唯一性(是/否/范围)、依赖关系(关联其他字段的条件约束)

### 验收标准多为定性描述

- **文档位置**: 需求文档 / 验收标准
- **问题描述**: 验收标准使用"操作成功""显示正常"等定性表述，无法作为测试通过的客观判断依据。不同测试人员可能对"正常"有不同理解。
- **影响范围**: 测试验收流程、回归测试的自动化判断
- **改进建议**: 将验收标准改为可观测的具体结果，例如"保存后列表页显示新记录"改为"保存后列表页在3秒内刷新，新增记录出现在列表顶部，记录数+1，搜索该记录可在1秒内查到"

## 🟢 优化建议

### 缺少测试数据说明

- **文档位置**: 需求文档 / 测试说明
- **问题描述**: 未提供测试数据的范围和示例，测试执行时需要临时构造数据，效率低且覆盖不完整。
- **影响范围**: 测试执行效率和用例覆盖完整性
- **改进建议**: 补充测试数据矩阵，覆盖：正常值、边界值(最大/最小/空)、特殊字符、超长输入、不同角色账号

### 错误提示文案未定义

- **文档位置**: 需求文档 / 交互设计
- **问题描述**: 各校验失败场景的错误提示文案未统一规定。不同开发可能写出不同风格的提示，影响用户体验一致性。
- **影响范围**: 用户交互体验的跨页面一致性
- **改进建议**: 定义错误提示文案规范：格式为"原因 + 修正指引"，例如"手机号格式不正确，请输入11位数字"而非"输入错误"

## 补充说明

- 核心业务流程描述清晰，可作为测试设计的主线
- 主要字段和操作已有基本定义
- 建议优先补充异常场景定义和字段校验规则，这两项阻塞测试设计的完整性
- 如果输入包含原型页面链接，建议逐页对照评审
"""

    # ── Output Parsing ──────────────────────────────────

    def _parse_result(self, raw: str, module_name: str) -> RequirementReviewResult:
        """Parse LLM output into RequirementReviewResult.

        Supports two formats:
        1. JSON (legacy stub / older LLM output) — parsed via _parse_json()
        2. Markdown (new prompt template v2) — parsed via regex section extraction
        """
        # Try JSON first (legacy format)
        json_data = self._parse_json(raw)
        if json_data and "dimensions" in json_data:
            return self._from_json(json_data, module_name, raw)

        # Parse as Markdown (new format)
        # Extract overall assessment
        overall = ""
        oa_match = re.search(r'##\s*整体评估\s*\n+(.*?)(?=\n##|\Z)', raw, re.DOTALL)
        if oa_match:
            overall = oa_match.group(1).strip()

        # Count items per severity section
        fatal_section = re.search(
            r'##\s*🔴\s*致命问题(.*?)(?=##\s*🟡|##\s*🟢|##\s*补充|$)', raw, re.DOTALL
        )
        high_section = re.search(
            r'##\s*🟡\s*高风险问题(.*?)(?=##\s*🟢|##\s*补充|$)', raw, re.DOTALL
        )

        fatal_items = len(re.findall(r'^###\s+', fatal_section.group(1), re.MULTILINE)) if fatal_section else 0
        high_items = len(re.findall(r'^###\s+', high_section.group(1), re.MULTILINE)) if high_section else 0

        # Determine risk level and readiness
        if fatal_items > 0:
            risk_level = "高"
            is_ready = False
        elif high_items > 3:
            risk_level = "中"
            is_ready = False
        elif high_items > 0:
            risk_level = "中"
            is_ready = True
        else:
            risk_level = "低"
            is_ready = True

        # Extract dimensions for backward compatibility
        dimensions = self._extract_dimensions_from_markdown(raw)

        # Extract module names from 涉及模块 section
        modules_match = re.search(
            r'##\s*涉及模块\s*\n+(.*?)(?=\n##|\Z)', raw, re.DOTALL
        )
        extracted_modules: list[str] = []
        if modules_match:
            extracted_modules = [
                m.strip().lstrip('- ') for m in modules_match.group(1).strip().split('\n') if m.strip()
            ]
            logger.info(f"[Parser] 提取到 {len(extracted_modules)} 个模块: {extracted_modules}")

        # Extract action items from 补充说明 section
        action_items: list[str] = []
        supplement = re.search(r'##\s*补充说明(.*?)(?=\n#|\Z)', raw, re.DOTALL)
        if supplement:
            action_items = re.findall(r'^\s*[-*]\s+(.*)', supplement.group(1), re.MULTILINE)
        if not action_items:
            parts: list[str] = []
            if fatal_items:
                parts.append(f"{fatal_items} 个致命问题")
            if high_items:
                parts.append(f"{high_items} 个高风险问题")
            action_items = [f"共发现 {'、'.join(parts)}" if parts else "未发现严重问题"]

        return RequirementReviewResult(
            module_name=module_name,
            overall_assessment=overall or raw[:500],
            is_ready_for_test_design=is_ready,
            risk_level=risk_level,
            dimensions=dimensions,
            action_items=action_items,
            raw_output=raw,
            extracted_modules=extracted_modules,
        )

    def _from_json(self, data: dict, module_name: str, raw: str) -> RequirementReviewResult:
        """Build RequirementReviewResult from legacy JSON format."""
        dims = []
        for d in data.get("dimensions", []):
            issues = [
                ReviewIssue(
                    severity=i.get("severity", ""),
                    description=i.get("description", ""),
                    suggestion=i.get("suggestion", ""),
                )
                for i in d.get("issues", [])
            ]
            dims.append(DimensionAssessment(
                name=d.get("name", ""),
                score=d.get("score", 3),
                strengths=d.get("strengths", []),
                issues=issues,
            ))

        return RequirementReviewResult(
            module_name=module_name or data.get("module_name", ""),
            overall_assessment=data.get("overall_assessment", ""),
            is_ready_for_test_design=data.get("is_ready_for_test_design", False),
            risk_level=data.get("risk_level", "中"),
            dimensions=dims,
            action_items=data.get("action_items", []),
            raw_output=raw,
        )

    def _extract_dimensions_from_markdown(self, raw: str) -> list[DimensionAssessment]:
        """Extract dimension assessments from Markdown review output.

        Maps the new-format severity sections (致命/高风险/优化建议)
        into three backward-compatible dimensions:
          - 功能性: fatal issues (completeness gaps)
          - 可测性: high-risk issues (test design blockers)
          - 用户体验: suggestion issues (UX improvements)
        """
        fatal_section = re.search(
            r'##\s*🔴\s*致命问题(.*?)(?=##\s*🟡|##\s*🟢|##\s*补充|$)', raw, re.DOTALL
        )
        high_section = re.search(
            r'##\s*🟡\s*高风险问题(.*?)(?=##\s*🟢|##\s*补充|$)', raw, re.DOTALL
        )
        suggest_section = re.search(
            r'##\s*🟢\s*优化建议(.*?)(?=##\s*补充|$)', raw, re.DOTALL
        )

        def _parse_issues(section_text: str | None, severity: str) -> list[ReviewIssue]:
            if not section_text:
                return []
            issues: list[ReviewIssue] = []
            blocks = re.split(r'\n(?=###\s+)', section_text)
            for block in blocks:
                block = block.strip()
                if not block or block.startswith('（'):
                    continue
                lines = block.split('\n')
                title = lines[0].replace('###', '').strip() if lines else ""
                desc = ""
                suggestion = ""
                for line in lines[1:]:
                    line_stripped = line.strip()
                    if line_stripped.startswith('- **改进建议**'):
                        suggestion = line_stripped.split('**', 2)[-1].strip().lstrip(':').strip()
                    elif line_stripped.startswith('- **问题描述**'):
                        desc = line_stripped.split('**', 2)[-1].strip().lstrip(':').strip()
                issues.append(ReviewIssue(
                    severity=severity,
                    description=desc or title,
                    suggestion=suggestion or title,
                ))
            return issues

        fatal_issues = _parse_issues(
            fatal_section.group(1) if fatal_section else None, "严重"
        )
        high_issues = _parse_issues(
            high_section.group(1) if high_section else None, "重要"
        )
        suggest_issues = _parse_issues(
            suggest_section.group(1) if suggest_section else None, "建议"
        )

        # Strengths extracted from 整体评估
        strengths_all: list[str] = []
        oa_match = re.search(r'##\s*整体评估\s*\n+(.*?)(?=\n##|\Z)', raw, re.DOTALL)
        if oa_match:
            oa_text = oa_match.group(1)
            # Positive sentences as strengths
            for sent in re.findall(r'[^。！？\n]+[。！？]', oa_text):
                sent = sent.strip()
                if any(kw in sent for kw in ['完整', '清晰', '合理', '良好', '规范', '明确']):
                    strengths_all.append(sent)

        dims: list[DimensionAssessment] = []

        # 功能性 — fatal + some high-risk issues
        func_issues = fatal_issues + [i for i in high_issues if any(
            kw in i.description for kw in ['字段', '数据', '校验', '完整性', '缺失', '未定义', '约束']
        )]
        func_score = max(1, 5 - len(func_issues))
        dims.append(DimensionAssessment(
            name="功能性",
            score=func_score,
            strengths=[s for s in strengths_all if any(
                kw in s for kw in ['流程', '字段', '功能', '操作', '业务']
            )] or ["基本业务流程有定义"],
            issues=func_issues if func_issues else [],
        ))

        # 可测性 — remaining high-risk issues
        test_issues = [i for i in high_issues if i not in func_issues]
        if fatal_issues:
            test_issues = fatal_issues + test_issues  # fatal also affects testability
            # Deduplicate
            seen = set()
            unique: list[ReviewIssue] = []
            for i in test_issues:
                key = i.description[:60]
                if key not in seen:
                    seen.add(key)
                    unique.append(i)
            test_issues = unique
        test_score = max(1, 5 - len(test_issues))
        dims.append(DimensionAssessment(
            name="可测性",
            score=test_score,
            strengths=[s for s in strengths_all if any(
                kw in s for kw in ['验收', '标准', '量化', '路径', '验证']
            )] or ["基本操作路径可识别"],
            issues=test_issues if test_issues else [],
        ))

        # 用户体验 — suggestion issues
        ux_issues = suggest_issues
        ux_score = max(1, 5 - len(ux_issues))
        dims.append(DimensionAssessment(
            name="用户体验",
            score=ux_score,
            strengths=[s for s in strengths_all if any(
                kw in s for kw in ['交互', '体验', '界面', '提示', '文案', '友好']
            )] or ["操作流程基本合理"],
            issues=ux_issues if ux_issues else [],
        ))

        return dims

    def _parse_json(self, raw: str) -> dict:
        """Parse JSON from LLM output, handling common formatting issues."""
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass

        code_match = re.search(r'```(?:json)?\s*\n?(.*?)\n?```', raw, re.DOTALL)
        if code_match:
            try:
                return json.loads(code_match.group(1))
            except json.JSONDecodeError:
                pass

        json_match = re.search(r'\{[\s\S]*\}', raw)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        return {}
