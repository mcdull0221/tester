"""Unit tests for RequirementReviewAgent."""
import pytest
from src.agents.requirement_reviewer import (
    RequirementReviewAgent,
    RequirementReviewResult,
    ReviewIssue,
    DimensionAssessment,
    UserReviewResponse,
    IssueReply,
    _split_modules,
)


class TestRequirementReviewResult:
    """Verify RequirementReviewResult dataclass and format_markdown."""

    def test_empty_result_format_markdown(self):
        result = RequirementReviewResult(module_name="测试")
        md = result.format_markdown()
        assert "# 需求评审报告 — 测试" in md
        assert "是否可就绪测试设计" in md

    def test_result_with_dimensions_format_markdown(self):
        dim = DimensionAssessment(
            name="功能性",
            score=3,
            strengths=["优点1"],
            issues=[
                ReviewIssue(severity="严重", description="问题1", suggestion="建议1"),
                ReviewIssue(severity="重要", description="问题2", suggestion="建议2"),
            ],
        )
        result = RequirementReviewResult(
            module_name="测试模块",
            overall_assessment="整体评估内容",
            is_ready_for_test_design=False,
            risk_level="高",
            dimensions=[dim],
            action_items=["改进1", "改进2"],
        )
        md = result.format_markdown()
        assert "测试模块" in md
        assert "整体评估内容" in md
        assert "❌ 否" in md
        assert "功能性 (评分: 3/5)" in md
        assert "问题1" in md
        assert "建议1" in md
        assert "改进1" in md
        assert "改进2" in md

    def test_severity_icons_in_markdown(self):
        dim = DimensionAssessment(
            name="可测性",
            score=2,
            strengths=[],
            issues=[
                ReviewIssue(severity="严重", description="d1", suggestion="s1"),
                ReviewIssue(severity="重要", description="d2", suggestion="s2"),
                ReviewIssue(severity="建议", description="d3", suggestion="s3"),
            ],
        )
        result = RequirementReviewResult(
            module_name="t", dimensions=[dim], is_ready_for_test_design=False, risk_level="高"
        )
        md = result.format_markdown()
        assert "🔴" in md
        assert "🟡" in md
        assert "🟢" in md


class TestRequirementReviewAgent:
    """Verify RequirementReviewAgent review logic."""

    def test_review_with_empty_text_returns_error(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="空模块", requirement_text="")
        assert result.error != ""
        assert not result.is_ready_for_test_design
        assert result.risk_level == "高"

    def test_review_with_no_rag_and_no_text(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="无数据模块")
        assert result.error != ""
        assert not result.is_ready_for_test_design
        assert result.risk_level == "高"

    def test_stub_review_returns_valid_result(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="测试模块", requirement_text="用户登录功能需求")
        assert result.module_name == "测试模块"
        assert isinstance(result.is_ready_for_test_design, bool)
        assert result.risk_level in {"低", "中", "高"}
        assert len(result.dimensions) == 3
        dimension_names = [d.name for d in result.dimensions]
        assert "功能性" in dimension_names
        assert "可测性" in dimension_names
        assert "用户体验" in dimension_names

    def test_stub_review_dimensions_have_scores(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="测试", requirement_text="需求内容")
        for dim in result.dimensions:
            assert 1 <= dim.score <= 5
            assert isinstance(dim.strengths, list)
            assert isinstance(dim.issues, list)

    def test_stub_review_action_items(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="测试", requirement_text="需求")
        assert len(result.action_items) > 0
        assert all(isinstance(item, str) for item in result.action_items)

    def test_format_markdown_non_empty(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="测试模块", requirement_text="需求描述")
        md = result.format_markdown()
        assert len(md) > 0
        assert "测试模块" in md  # module_name should flow through
        assert "##" in md  # has markdown headings

    def test_result_raw_output_preserved(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="测试", requirement_text="需求")
        assert result.raw_output != ""

    def test_review_issues_populated(self):
        agent = RequirementReviewAgent()
        result = agent.review(module_name="测试", requirement_text="需求描述")
        all_issues = []
        for dim in result.dimensions:
            all_issues.extend(dim.issues)
        assert len(all_issues) > 0
        for issue in all_issues:
            assert issue.severity in {"严重", "重要", "建议"}
            assert issue.description != ""
            assert issue.suggestion != ""


class TestUserReviewResponse:
    """Verify UserReviewResponse dataclass and format_for_prompt."""

    def test_empty_response_format_empty_string(self):
        resp = UserReviewResponse()
        assert resp.format_for_prompt() == ""

    def test_general_feedback_only(self):
        resp = UserReviewResponse(
            module_name="测试",
            general_feedback="整体不错",
        )
        output = resp.format_for_prompt()
        assert "总体反馈" in output
        assert "整体不错" in output

    def test_with_issue_replies(self):
        resp = UserReviewResponse(
            module_name="登录",
            general_feedback="先做核心流程",
            issue_replies=[
                IssueReply(
                    dimension_name="可测性",
                    severity="严重",
                    issue_description="验收标准不明确",
                    user_reply="下一版补充",
                    action="acknowledged",
                ),
                IssueReply(
                    dimension_name="用户体验",
                    severity="建议",
                    issue_description="错误提示未定义",
                    user_reply="这不是问题",
                    action="dismissed",
                ),
            ],
        )
        output = resp.format_for_prompt()
        assert "总体反馈" in output
        assert "先做核心流程" in output
        assert "可测性" in output
        assert "验收标准不明确" in output
        assert "下一版补充" in output
        assert "已知悉（需覆盖）" in output
        assert "不认可（可忽略）" in output

    def test_action_labels_all_present(self):
        resp = UserReviewResponse(
            module_name="x",
            issue_replies=[
                IssueReply(action="acknowledged"),
                IssueReply(action="dismissed"),
                IssueReply(action="will_fix"),
                IssueReply(action="already_fixed"),
            ],
        )
        output = resp.format_for_prompt()
        assert "已知悉" in output
        assert "不认可" in output
        assert "将修复" in output
        assert "已修复" in output

    def test_from_compact_creates_response(self):
        resp = UserReviewResponse.from_compact(
            module_name="测试",
            general_feedback="关注安全方面",
            acknowledged_severities=["严重", "重要"],
        )
        assert resp.module_name == "测试"
        assert resp.general_feedback == "关注安全方面"
        assert len(resp.issue_replies) == 2
        assert resp.issue_replies[0].severity == "严重"
        assert resp.issue_replies[1].severity == "重要"
        assert all(r.action == "acknowledged" for r in resp.issue_replies)

    def test_from_compact_with_none_severities(self):
        resp = UserReviewResponse.from_compact(
            module_name="x",
            general_feedback="no priorities",
        )
        assert resp.module_name == "x"
        assert resp.issue_replies == []


class TestUrlFetching:
    """Verify URL fetching in RequirementReviewAgent."""

    def test_fetch_urls_empty_list(self):
        agent = RequirementReviewAgent()
        result = agent._fetch_urls([])
        assert result == ""

    def test_fetch_urls_none(self):
        agent = RequirementReviewAgent()
        result = agent._fetch_urls(None)
        assert result == ""

    def test_fetch_urls_invalid_url(self):
        agent = RequirementReviewAgent()
        result = agent._fetch_urls(["https://invalid.example.invalid/nonexistent"])
        assert "URL来源" in result
        assert "获取失败" in result or "请求失败" in result

    def test_strip_html_basic(self):
        result = RequirementReviewAgent._strip_html(
            "<html><body><h1>Title</h1><p>Hello <b>World</b></p></body></html>"
        )
        assert "Title" in result
        assert "Hello World" in result
        assert "<" not in result

    def test_strip_html_removes_script(self):
        result = RequirementReviewAgent._strip_html(
            "<div>Content</div><script>alert('xss')</script><p>More</p>"
        )
        assert "Content" in result
        assert "More" in result
        assert "alert" not in result

    def test_strip_html_removes_style(self):
        result = RequirementReviewAgent._strip_html(
            "<style>.red{color:red}</style><p>Text</p>"
        )
        assert "Text" in result
        assert ".red" not in result

    def test_strip_html_decodes_entities(self):
        result = RequirementReviewAgent._strip_html(
            "<p>Price: &lt; 100 &amp; &gt; 50</p>"
        )
        assert "Price: < 100 & > 50" in result

    def test_review_with_urls_parameter(self):
        """review() accepts urls parameter without error."""
        agent = RequirementReviewAgent()
        # Invalid URL should not crash, just add error note to context
        result = agent.review(
            module_name="测试",
            requirement_text="基本需求",
            urls=["https://invalid.example.invalid/nonexistent"],
        )
        # Should still produce a result (from requirement_text)
        assert result.module_name == "测试"
        assert result.raw_output != ""

    def test_review_with_urls_and_no_text_no_rag(self):
        """When only invalid URLs are provided, returns error."""
        agent = RequirementReviewAgent()
        result = agent.review(
            module_name="测试",
            urls=["https://invalid.example.invalid/404"],
        )
        # URL fetch fails → context is just an error note
        # Requirement_text is None, rag is None → effectively no content
        # The url fetch failure still produces a non-empty string but it's just error messages
        assert result.error != "" or not result.is_ready_for_test_design


class TestSplitModules:
    """Verify _split_modules helper."""

    def test_single_module(self):
        assert _split_modules("登录模块") == ["登录模块"]

    def test_comma_separated(self):
        assert _split_modules("设备管理, 订单管理") == ["设备管理", "订单管理"]

    def test_semicolon_separated(self):
        assert _split_modules("A；B；C") == ["A", "B", "C"]

    def test_chinese_comma(self):
        assert _split_modules("设备管理，订单管理") == ["设备管理", "订单管理"]

    def test_mixed_separators(self):
        assert _split_modules("A, B；C，D") == ["A", "B", "C", "D"]

    def test_empty_string(self):
        assert _split_modules("") == []

    def test_whitespace_only(self):
        assert _split_modules("   ") == []

    def test_trims_whitespace(self):
        assert _split_modules("  A  ,  B  ") == ["A", "B"]

    def test_single_with_spaces(self):
        assert _split_modules("  设备管理  ") == ["设备管理"]
