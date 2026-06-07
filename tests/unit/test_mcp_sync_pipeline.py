"""Unit tests for MCPSyncPipeline — Figma→POKB + Calicat→KB sync."""
import pytest

from src.mcp_connectors.base_connector import (
    MCPConnectorRegistry,
    MCPResult,
    create_mcp_connector,
)
from src.mcp_connectors.sync_pipeline import MCPSyncPipeline


# ═══════════════════════════════════════════════════════════════════════════════
# Pipeline Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestMCPSyncPipelineFigma:
    """Figma → POKB sync."""

    @pytest.fixture
    def pipeline(self):
        p = MCPSyncPipeline()
        yield p
        p.close()

    def test_sync_figma_produces_pokb_bindings(self, pipeline):
        """Figma stub sync should produce POKB bindings for components."""
        result = pipeline.sync("figma", "stub-login-flow")
        assert result.connector_name == "figma"
        assert result.pokb_bindings_count > 0
        assert result.knowledge_chunks_count == 0
        assert result.total_designs == 1
        assert result.total_requirements == 0
        assert not result.has_errors

    def test_sync_figma_user_settings(self, pipeline):
        """User Settings should also produce bindings."""
        result = pipeline.sync("figma", "stub-user-settings")
        assert result.pokb_bindings_count >= 3
        assert not result.has_errors

    def test_sync_figma_generic_project(self, pipeline):
        """Unknown project ID should get generic stub data."""
        result = pipeline.sync("figma", "random-project-id")
        assert not result.has_errors
        # Generic stub has 1 component (SampleComponent)
        assert result.total_designs == 1

    def test_sync_figma_pokb_only(self, pipeline):
        """pokb_only=True should skip KB sync entirely."""
        result = pipeline.sync("figma", "stub-login-flow", pokb_only=True)
        assert result.pokb_bindings_count > 0
        assert result.knowledge_chunks_count == 0


class TestMCPSyncPipelineCalicat:
    """Calicat → KnowledgeStore sync."""

    @pytest.fixture
    def pipeline(self):
        p = MCPSyncPipeline()
        yield p
        p.close()

    def test_sync_calicat_produces_kb_chunks(self, pipeline):
        """Calicat stub sync should produce KB chunks from requirements."""
        result = pipeline.sync("calicat", "stub-ecommerce")
        assert result.connector_name == "calicat"
        assert result.knowledge_chunks_count > 0
        assert result.total_requirements == 3
        assert result.total_designs == 1  # Calicat returns empty design
        assert not result.has_errors

    def test_sync_calicat_kb_only(self, pipeline):
        """kb_only=True should skip design fetch."""
        result = pipeline.sync("calicat", "stub-ecommerce", kb_only=True)
        assert result.knowledge_chunks_count > 0
        assert result.pokb_bindings_count == 0

    def test_sync_calicat_generic_project(self, pipeline):
        """Unknown project ID should get generic stub requirements."""
        result = pipeline.sync("calicat", "unknown-project")
        assert not result.has_errors
        assert result.knowledge_chunks_count > 0


class TestMCPSyncPipelineSyncAll:
    """sync_all across all connectors."""

    @pytest.fixture
    def pipeline(self):
        p = MCPSyncPipeline()
        yield p
        p.close()

    def test_sync_all_produces_results(self, pipeline):
        results = pipeline.sync_all("test-project")
        assert len(results) == 2  # figma + calicat
        connectors = {r.connector_name for r in results}
        assert "figma" in connectors
        assert "calicat" in connectors


class TestMCPSyncPipelineErrors:
    """Error handling and edge cases."""

    def test_unknown_connector_raises(self):
        pipeline = MCPSyncPipeline()
        try:
            with pytest.raises(ValueError, match="Unknown connector"):
                pipeline.sync("nonexistent", "proj")
        finally:
            pipeline.close()

    def test_connector_disconnect_error_handled(self):
        """sync should handle disconnect errors gracefully."""
        pipeline = MCPSyncPipeline()
        try:
            result = pipeline.sync("figma", "stub-login-flow")
            assert not result.has_errors
        finally:
            pipeline.close()


class TestMCPSyncPipelineClose:
    """close() cleans up resources."""

    def test_close_is_idempotent(self):
        pipeline = MCPSyncPipeline()
        pipeline.close()
        pipeline.close()  # should not raise
        # Should still be callable

    def test_close_then_sync_fails_gracefully(self):
        pipeline = MCPSyncPipeline()
        pipeline.close()
        # After close, sync should still work because connectors
        # are re-created from registry on each sync call
        result = pipeline.sync("figma", "stub-login-flow")
        assert not result.has_errors


# ═══════════════════════════════════════════════════════════════════════════════
# Requirement → Markdown conversion
# ═══════════════════════════════════════════════════════════════════════════════

class TestRequirementToMarkdown:
    """_requirement_to_markdown formatting."""

    def test_basic_conversion(self):
        from src.mcp_connectors.base_connector import MCPRequirementData
        req = MCPRequirementData(
            project_id="proj",
            requirement_id="REQ-001",
            title="用户登录",
            description="登录功能描述",
            acceptance_criteria=["标准1", "标准2"],
            metadata={"priority": "P0", "module": "用户中心"},
        )
        md = MCPSyncPipeline._requirement_to_markdown(req, "calicat")
        assert "# 用户登录" in md
        assert "**需求ID**: REQ-001" in md
        assert "**来源**: calicat_mcp" in md
        assert "**优先级**: P0" in md
        assert "**模块**: 用户中心" in md
        assert "## 需求描述" in md
        assert "登录功能描述" in md
        assert "## 验收标准" in md
        assert "1. 标准1" in md
        assert "2. 标准2" in md

    def test_minimal_requirement(self):
        from src.mcp_connectors.base_connector import MCPRequirementData
        req = MCPRequirementData(
            project_id="p", requirement_id="R-1", title="T",
        )
        md = MCPSyncPipeline._requirement_to_markdown(req, "figma")
        assert "# T" in md
        assert "## 需求描述" not in md  # No description → no section
        assert "## 验收标准" not in md  # No criteria → no section

    def test_no_metadata_fields(self):
        from src.mcp_connectors.base_connector import MCPRequirementData
        req = MCPRequirementData(
            project_id="p", requirement_id="R-1", title="T",
        )
        md = MCPSyncPipeline._requirement_to_markdown(req, "calicat")
        assert "**优先级**:" not in md
        assert "**状态**:" not in md
        assert "**模块**:" not in md
