"""Unit tests for MCP connectors — stub connectors, registry, factory, dataclasses."""
import pytest
import os

from src.mcp_connectors.base_connector import (
    BaseMCPConnector,
    MCPConnectorRegistry,
    MCPDesignData,
    MCPDesignNode,
    MCPProject,
    MCPRequirementData,
    MCPResult,
    create_mcp_connector,
)
from src.mcp_connectors.figma_connector import (
    StubFigmaConnector,
    _infer_selector_from_node,
    _parse_figma_node,
)
from src.mcp_connectors.calicat_connector import StubCalicatConnector


# ═══════════════════════════════════════════════════════════════════════════════
# Dataclass Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestMCPProject:
    """MCPProject dataclass."""

    def test_creation_minimal(self):
        p = MCPProject(project_id="p1", name="Test")
        assert p.project_id == "p1"
        assert p.name == "Test"
        assert p.description == ""
        assert p.source == ""
        assert p.metadata == {}

    def test_creation_full(self):
        p = MCPProject(
            project_id="file-123",
            name="Login Flow",
            description="Login screens",
            source="figma",
            metadata={"file_key": "abc", "version": "2.0"},
        )
        assert p.source == "figma"
        assert p.metadata["file_key"] == "abc"

    def test_frozen(self):
        p = MCPProject(project_id="p1", name="Test")
        with pytest.raises(Exception):
            p.name = "Changed"  # type: ignore


class TestMCPDesignNode:
    """MCPDesignNode recursive tree."""

    def test_leaf_node(self):
        node = MCPDesignNode(node_id="n1", name="Button", node_type="COMPONENT")
        assert node.node_type == "COMPONENT"
        assert len(node.children) == 0
        assert node.flatten() == [node]

    def test_tree_flatten(self):
        leaf1 = MCPDesignNode(node_id="l1", name="A", node_type="TEXT")
        leaf2 = MCPDesignNode(node_id="l2", name="B", node_type="TEXT")
        parent = MCPDesignNode(
            node_id="p1", name="Frame", node_type="FRAME",
            children=(leaf1, leaf2),
        )
        flat = parent.flatten()
        assert len(flat) == 3
        assert [n.name for n in flat] == ["Frame", "A", "B"]

    def test_find_by_type(self):
        btn1 = MCPDesignNode(node_id="b1", name="OK", node_type="COMPONENT")
        btn2 = MCPDesignNode(node_id="b2", name="Cancel", node_type="COMPONENT")
        txt = MCPDesignNode(node_id="t1", name="Label", node_type="TEXT")
        root = MCPDesignNode(
            node_id="r1", name="Root", node_type="FRAME",
            children=(btn1, btn2, txt),
        )
        comps = root.find_by_type("COMPONENT")
        assert len(comps) == 2
        assert comps[0].name == "OK"

    def test_find_by_name_exact(self):
        node = MCPDesignNode(node_id="x", name="LoginButton", node_type="COMPONENT")
        found = node.find_by_name("LoginButton", exact=True)
        assert len(found) == 1

    def test_find_by_name_fuzzy(self):
        node = MCPDesignNode(
            node_id="x", name="LoginButton", node_type="COMPONENT",
            children=(
                MCPDesignNode(node_id="c", name="login-link", node_type="TEXT"),
            ),
        )
        found = node.find_by_name("login")
        assert len(found) == 2  # LoginButton + login-link

    def test_frozen(self):
        node = MCPDesignNode(node_id="n1", name="Test", node_type="TEXT")
        with pytest.raises(Exception):
            node.name = "Changed"  # type: ignore


class TestMCPDesignData:
    """MCPDesignData with node trees."""

    def test_empty_design(self):
        d = MCPDesignData(project_id="p1", file_name="Empty.fig")
        assert d.is_empty
        assert d.node_count == 0

    def test_design_with_nodes(self):
        btn = MCPDesignNode(node_id="b1", name="Submit", node_type="COMPONENT")
        d = MCPDesignData(
            project_id="p1", file_name="Form.fig", nodes=(btn,),
        )
        assert not d.is_empty
        assert d.node_count == 1

    def test_find_components(self):
        comp1 = MCPDesignNode(node_id="c1", name="A", node_type="COMPONENT")
        comp2 = MCPDesignNode(node_id="c2", name="B", node_type="INSTANCE")
        txt = MCPDesignNode(node_id="t1", name="C", node_type="TEXT")
        root = MCPDesignNode(
            node_id="r1", name="Root", node_type="FRAME",
            children=(comp1, comp2, txt),
        )
        d = MCPDesignData(project_id="p1", file_name="F.fig", nodes=(root,))
        comps = d.find_components()
        assert len(comps) == 2

    def test_variables(self):
        d = MCPDesignData(
            project_id="p1", file_name="V.fig",
            variables={"colors": {"primary": "#1890FF"}},
        )
        assert d.variables["colors"]["primary"] == "#1890FF"


class TestMCPRequirementData:
    """MCPRequirementData."""

    def test_creation(self):
        req = MCPRequirementData(
            project_id="proj-1",
            requirement_id="REQ-001",
            title="User Login",
            description="Login with email and password.",
            acceptance_criteria=["Valid credentials → dashboard", "Invalid → error"],
            metadata={"priority": "P0"},
        )
        assert req.title == "User Login"
        assert len(req.acceptance_criteria) == 2
        assert req.metadata["priority"] == "P0"

    def test_defaults(self):
        req = MCPRequirementData(
            project_id="p1", requirement_id="REQ-001", title="T",
        )
        assert req.description == ""
        assert req.acceptance_criteria == []
        assert req.metadata == {}


class TestMCPResult:
    """MCPResult aggregate."""

    def test_empty_result(self):
        r = MCPResult(connector_name="figma", project_id="p1")
        assert r.is_empty
        assert r.total_designs == 0
        assert r.total_requirements == 0
        assert not r.has_errors

    def test_with_data(self):
        d = MCPDesignData(project_id="p1", file_name="F.fig")
        req = MCPRequirementData(
            project_id="p1", requirement_id="R1", title="T",
        )
        r = MCPResult(
            connector_name="figma", project_id="p1",
            design_data=(d,), requirement_data=(req,),
            pokb_bindings_count=3, knowledge_chunks_count=5,
        )
        assert r.total_designs == 1
        assert r.total_requirements == 1
        assert r.pokb_bindings_count == 3
        assert r.knowledge_chunks_count == 5

    def test_with_errors(self):
        r = MCPResult(
            connector_name="figma", project_id="p1",
            errors=("Connection failed", "Timeout"),
        )
        assert r.has_errors
        assert len(r.errors) == 2

    def test_to_summary(self):
        r = MCPResult(
            connector_name="calicat", project_id="proj",
            pokb_bindings_count=0, knowledge_chunks_count=12,
        )
        summary = r.to_summary()
        assert "calicat" in summary
        assert "12" in summary


# ═══════════════════════════════════════════════════════════════════════════════
# Stub Connector Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestStubFigmaConnector:
    """StubFigmaConnector returns deterministic synthetic data."""

    @pytest.fixture
    def figma(self):
        return StubFigmaConnector()

    def test_name(self, figma):
        assert figma.name == "figma"

    def test_connect_disconnect(self, figma):
        figma.connect()
        assert figma.is_connected()
        figma.disconnect()
        # Stub stays connected even after disconnect (by design for testability)
        # Actually let's check the implementation...
        assert figma.is_connected()  # Stub always returns True

    def test_list_projects(self, figma):
        projects = figma.list_projects()
        assert len(projects) == 2
        names = {p.name for p in projects}
        assert "Login Flow" in names
        assert "User Settings" in names
        assert all(p.source == "figma" for p in projects)

    def test_fetch_login_flow(self, figma):
        design = figma.fetch_design_data("stub-login-flow")
        assert design.file_name == "LoginFlow.fig"
        assert not design.is_empty
        assert design.node_count >= 10

        components = design.find_components()
        assert len(components) >= 5
        comp_names = {c.name for c in components}
        assert "LoginButton" in comp_names
        assert "UsernameInput" in comp_names

    def test_fetch_user_settings(self, figma):
        design = figma.fetch_design_data("stub-user-settings")
        assert design.file_name == "UserSettings.fig"
        components = design.find_components()
        assert len(components) >= 3

    def test_fetch_generic_fallback(self, figma):
        design = figma.fetch_design_data("unknown-project")
        assert design.metadata.get("stub") is True

    def test_fetch_requirement_returns_empty(self, figma):
        reqs = figma.fetch_requirement_data("stub-login-flow")
        assert reqs == []


class TestStubCalicatConnector:
    """StubCalicatConnector returns deterministic synthetic requirements."""

    @pytest.fixture
    def calicat(self):
        return StubCalicatConnector()

    def test_name(self, calicat):
        assert calicat.name == "calicat"

    def test_connect_disconnect(self, calicat):
        calicat.connect()
        assert calicat.is_connected()
        calicat.disconnect()
        assert calicat.is_connected()  # Stub always True

    def test_list_projects(self, calicat):
        projects = calicat.list_projects()
        assert len(projects) == 1
        assert projects[0].name == "电商平台"
        assert projects[0].source == "calicat"

    def test_fetch_requirements_ecommerce(self, calicat):
        reqs = calicat.fetch_requirement_data("stub-ecommerce")
        assert len(reqs) == 3

        ids = {r.requirement_id for r in reqs}
        assert "REQ-001" in ids
        assert "REQ-002" in ids
        assert "REQ-003" in ids

        # Verify structure
        req1 = reqs[0]
        assert req1.title == "用户登录功能"
        assert len(req1.acceptance_criteria) == 6
        assert req1.metadata.get("priority") == "P0"

    def test_fetch_requirements_generic_fallback(self, calicat):
        reqs = calicat.fetch_requirement_data("unknown-project")
        assert len(reqs) == 1
        assert reqs[0].requirement_id == "REQ-STUB-001"
        assert reqs[0].metadata.get("stub") is True

    def test_fetch_design_returns_empty(self, calicat):
        design = calicat.fetch_design_data("stub-ecommerce")
        assert design.is_empty
        assert "requirement platform" in design.metadata.get("note", "")


# ═══════════════════════════════════════════════════════════════════════════════
# Selector Inference Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestSelectorInference:
    """_infer_selector_from_node logic."""

    def test_component_with_name(self):
        node = MCPDesignNode(
            node_id="c1", name="LoginButton", node_type="COMPONENT",
        )
        sel = _infer_selector_from_node(node)
        assert sel == '[data-name="LoginButton"]'

    def test_instance_with_name(self):
        node = MCPDesignNode(
            node_id="c1", name="SubmitBtn", node_type="INSTANCE",
        )
        sel = _infer_selector_from_node(node)
        assert sel == '[data-name="SubmitBtn"]'

    def test_text_node(self):
        node = MCPDesignNode(
            node_id="t1", name="登录", node_type="TEXT",
        )
        sel = _infer_selector_from_node(node)
        assert sel == 'text="登录"'

    def test_frame_fallback_to_testid(self):
        node = MCPDesignNode(
            node_id="f1", name="Login Form", node_type="FRAME",
        )
        sel = _infer_selector_from_node(node)
        assert sel == '[data-testid="login-form"]'

    def test_unknown_type_fallback(self):
        node = MCPDesignNode(
            node_id="u1", name="", node_type="RECTANGLE",
        )
        sel = _infer_selector_from_node(node)
        assert sel == "div"


# ═══════════════════════════════════════════════════════════════════════════════
# Node Parsing Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestParseFigmaNode:
    """_parse_figma_node conversion from raw dict."""

    def test_simple_node(self):
        raw = {"id": "1:2", "name": "Button", "type": "COMPONENT"}
        node = _parse_figma_node(raw)
        assert node.node_id == "1:2"
        assert node.name == "Button"
        assert node.node_type == "COMPONENT"
        assert len(node.children) == 0

    def test_nested_nodes(self):
        raw = {
            "id": "1:1", "name": "Frame", "type": "FRAME",
            "children": [
                {"id": "1:2", "name": "Label", "type": "TEXT"},
                {"id": "1:3", "name": "Input", "type": "COMPONENT",
                 "componentProperties": {"placeholder": "Enter text"}},
            ],
        }
        node = _parse_figma_node(raw)
        assert len(node.children) == 2
        assert node.children[0].name == "Label"
        assert node.children[1].properties.get("componentProperties") is not None

    def test_metadata_separation(self):
        raw = {
            "id": "x", "name": "N", "type": "TEXT",
            "absoluteBoundingBox": {"x": 0, "y": 0, "width": 100, "height": 20},
            "fills": [{"color": "#000"}],
        }
        node = _parse_figma_node(raw)
        assert "fills" in node.properties
        assert "absoluteBoundingBox" in node.metadata


# ═══════════════════════════════════════════════════════════════════════════════
# Registry & Factory Tests
# ═══════════════════════════════════════════════════════════════════════════════

class TestMCPConnectorRegistry:
    """MCPConnectorRegistry dispatch."""

    @pytest.fixture
    def registry(self):
        return MCPConnectorRegistry()

    def test_auto_registers_connectors(self, registry):
        names = registry.list_names()
        assert "figma" in names
        assert "calicat" in names
        assert len(registry) == 2

    def test_get_returns_stub_by_default(self, registry):
        figma = registry.get("figma")
        assert figma is not None
        assert "Stub" in type(figma).__name__

    def test_contains(self, registry):
        assert "figma" in registry
        assert "unknown" not in registry

    def test_register_custom(self, registry):
        class CustomConnector(BaseMCPConnector):
            name = "custom"
            def connect(self): pass
            def disconnect(self): pass
            def is_connected(self): return False
            def list_projects(self): return []
            def fetch_design_data(self, pid): return MCPDesignData(project_id=pid, file_name="")
            def fetch_requirement_data(self, pid): return []

        registry.register("custom", CustomConnector())
        assert "custom" in registry
        assert len(registry) == 3


class TestCreateMCPConnector:
    """create_mcp_connector factory."""

    def test_figma_stub_without_token(self, monkeypatch):
        monkeypatch.delenv("FIGMA_ACCESS_TOKEN", raising=False)
        conn = create_mcp_connector("figma")
        assert "Stub" in type(conn).__name__

    def test_calicat_stub_without_token(self, monkeypatch):
        monkeypatch.delenv("CALICAT_ACCESS_TOKEN", raising=False)
        conn = create_mcp_connector("calicat")
        assert "Stub" in type(conn).__name__

    def test_unknown_connector_raises(self):
        with pytest.raises(ValueError, match="Unknown MCP connector"):
            create_mcp_connector("photoshop")

    def test_figma_with_token_creates_real(self, monkeypatch):
        monkeypatch.setenv("FIGMA_ACCESS_TOKEN", "test-token")
        try:
            conn = create_mcp_connector("figma")
            assert "FigmaConnector" in type(conn).__name__
            assert "Stub" not in type(conn).__name__
        finally:
            monkeypatch.delenv("FIGMA_ACCESS_TOKEN", raising=False)

    def test_calicat_with_token_creates_real(self, monkeypatch):
        monkeypatch.setenv("CALICAT_ACCESS_TOKEN", "test-token")
        try:
            conn = create_mcp_connector("calicat")
            assert "CalicatConnector" in type(conn).__name__
            assert "Stub" not in type(conn).__name__
        finally:
            monkeypatch.delenv("CALICAT_ACCESS_TOKEN", raising=False)
