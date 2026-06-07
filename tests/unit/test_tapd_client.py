"""Unit tests for TapdClient — TAPD API integration."""

import pytest
from src.integrations.tapd_client import TapdClient


class TestTapdClientInit:
    """Tests for TapdClient initialization and configuration."""

    def test_default_unconfigured(self):
        """Without credentials, client reports unconfigured."""
        client = TapdClient(
            api_user="",
            api_password="",
            workspace_id="",
        )
        assert not client.is_configured

    def test_configured_with_creds(self):
        """With all credentials, client reports configured."""
        client = TapdClient(
            api_user="test_user",
            api_password="test_pass",
            workspace_id="12345",
        )
        assert client.is_configured

    def test_partial_config(self):
        """Missing any credential means unconfigured."""
        client = TapdClient(
            api_user="test_user",
            api_password="",
            workspace_id="12345",
        )
        assert not client.is_configured


class TestTapdClientOperations:
    """Tests for TapdClient operations in stub/unconfigured mode."""

    @pytest.fixture
    def unconfigured_client(self):
        return TapdClient(api_user="", api_password="", workspace_id="")

    @pytest.fixture
    def configured_client(self):
        return TapdClient(
            api_user="u", api_password="p", workspace_id="ws"
        )

    def test_create_bug_unconfigured(self, unconfigured_client):
        result = unconfigured_client.create_bug({"bug_title": "test"})
        assert result is None

    def test_create_bug_already_has_tapd_id(self, configured_client):
        """When defect already has tapd_id, skip creation."""
        result = configured_client.create_bug({
            "bug_title": "test",
            "tapd_id": "1234567890123456789",
        })
        assert result == "1234567890123456789"

    def test_update_bug_unconfigured(self, unconfigured_client):
        result = unconfigured_client.update_bug("123", {"status": "new"})
        assert result is False

    def test_get_bug_unconfigured(self, unconfigured_client):
        result = unconfigured_client.get_bug("123")
        assert result is None

    def test_list_bugs_unconfigured(self, unconfigured_client):
        result = unconfigured_client.list_bugs()
        assert result == []


class TestFieldMapping:
    """Tests for status and severity field mappings."""

    def test_status_local_to_tapd(self):
        assert TapdClient.map_status_local_to_tapd("新建") == "new"
        assert TapdClient.map_status_local_to_tapd("已修复") == "resolved"
        assert TapdClient.map_status_local_to_tapd("已关闭") == "closed"

    def test_status_tapd_to_local(self):
        assert TapdClient.map_status_tapd_to_local("new") == "新建"
        assert TapdClient.map_status_tapd_to_local("resolved") == "已修复"
        assert TapdClient.map_status_tapd_to_local("closed") == "已关闭"

    def test_status_roundtrip(self):
        for local in TapdClient.STATUS_MAP:
            tapd = TapdClient.map_status_local_to_tapd(local)
            back = TapdClient.map_status_tapd_to_local(tapd)
            assert back == local

    def test_severity_map(self):
        assert TapdClient.SEVERITY_MAP["致命"] == "fatal"
        assert TapdClient.SEVERITY_MAP["严重"] == "serious"
        assert TapdClient.SEVERITY_MAP["一般"] == "normal"
        assert TapdClient.SEVERITY_MAP["建议"] == "advice"
