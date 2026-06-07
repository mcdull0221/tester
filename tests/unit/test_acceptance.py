"""Unit tests for AcceptanceAgent — fix verification."""

import pytest
from src.agents.acceptance import AcceptanceAgent, AcceptanceResult


class TestAcceptanceResult:
    """Tests for the AcceptanceResult frozen dataclass."""

    def test_accepted_result(self):
        result = AcceptanceResult(
            accepted=True,
            rerun_results=[("TC-001", True, 120)],
            action_taken="已关闭",
            note="全部通过",
        )
        assert result.accepted is True
        assert result.action_taken == "已关闭"
        assert len(result.rerun_results) == 1

    def test_rejected_result(self):
        result = AcceptanceResult(
            accepted=False,
            rerun_results=[("TC-001", False, 45)],
            action_taken="重新打开",
            note="验收失败",
        )
        assert not result.accepted
        assert result.action_taken == "重新打开"

    def test_default_diagnosis_none(self):
        result = AcceptanceResult(
            accepted=True,
            rerun_results=[],
            action_taken="已关闭",
            note="",
        )
        assert result.diagnosis is None

    def test_immutable(self):
        result = AcceptanceResult(
            accepted=True,
            rerun_results=[],
            action_taken="已关闭",
            note="",
        )
        with pytest.raises(Exception):
            result.accepted = False


class TestAcceptanceAgent:
    """Tests for AcceptanceAgent."""

    def test_init_default(self):
        agent = AcceptanceAgent()
        assert agent is not None
        assert agent._headless is True

    def test_init_headless_false(self):
        agent = AcceptanceAgent(headless=False)
        assert agent._headless is False

    def test_accept_nonexistent_defect(self):
        """When defect doesn't exist, returns manual review."""
        agent = AcceptanceAgent()
        result = agent.accept("BUG-NONEXISTENT")
        assert not result.accepted
        assert result.action_taken == "人工裁决"
        assert "不存在" in result.note
