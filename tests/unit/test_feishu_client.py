"""Unit tests for FeishuNotifier — webhook notification client."""

import pytest
from src.integrations.feishu_client import FeishuNotifier


class TestFeishuNotifierInit:
    """Tests for FeishuNotifier initialization."""

    def test_default_unconfigured(self):
        notifier = FeishuNotifier(webhook_url="")
        assert not notifier.is_configured

    def test_configured_with_url(self):
        notifier = FeishuNotifier(webhook_url="https://hooks.feishu.cn/test")
        assert notifier.is_configured is True

    def test_configured_property(self):
        notifier = FeishuNotifier(webhook_url="")
        assert not notifier.is_configured


class TestFeishuNotifierOperations:
    """Tests for FeishuNotifier operations."""

    @pytest.fixture
    def unconfigured_notifier(self):
        return FeishuNotifier(webhook_url="")

    def test_test_plan_complete_noop(self, unconfigured_notifier):
        """Unconfigured notifier is silent no-op."""
        result = unconfigured_notifier.test_plan_complete(
            "Test Plan", 10, 9, 1, 30000
        )
        assert result is None

    def test_bug_created_noop(self, unconfigured_notifier):
        result = unconfigured_notifier.bug_created(
            "BUG-001", "Test Bug", "一般"
        )
        assert result is None

    def test_bug_resolved_noop(self, unconfigured_notifier):
        result = unconfigured_notifier.bug_resolved("BUG-001", "Fixed")
        assert result is None

    def test_acceptance_failed_noop(self, unconfigured_notifier):
        result = unconfigured_notifier.acceptance_failed(
            "BUG-001", "Still failing"
        )
        assert result is None

    def test_send_text_noop(self, unconfigured_notifier):
        result = unconfigured_notifier.send_text("hello")
        assert result is None

    def test_send_card_noop(self, unconfigured_notifier):
        result = unconfigured_notifier.send_card({})
        assert result is None

    def test_bug_created_with_buttons_noop(self, unconfigured_notifier):
        result = unconfigured_notifier.bug_created_with_buttons(
            "BUG-001", "Test Bug", "一般"
        )
        assert result is None


class TestCardBuilding:
    """Tests for card template building."""

    def test_build_card_structure(self):
        notifier = FeishuNotifier(webhook_url="https://hooks.test")
        card = notifier._build_card("Test Title", "Test Content")
        assert card["header"]["title"]["content"] == "Test Title"
        assert card["header"]["template"] == "blue"
        elements = card["elements"]
        assert len(elements) == 3  # markdown + hr + note
        assert elements[0]["tag"] == "markdown"
        assert elements[0]["content"] == "Test Content"
        assert elements[1]["tag"] == "hr"
        assert elements[2]["tag"] == "note"

    def test_build_card_with_actions(self):
        notifier = FeishuNotifier(webhook_url="https://hooks.test")
        actions = [{"tag": "button", "text": {"tag": "plain_text", "content": "Click"}}]
        card = notifier._build_card("Title", "Content", actions=actions)
        elements = card["elements"]
        assert len(elements) == 4  # markdown + action + hr + note
        assert elements[1]["tag"] == "action"
        assert len(elements[1]["actions"]) == 1
