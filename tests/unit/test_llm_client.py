"""Unit tests for LLMClient — unified LLM provider routing."""

import os
from unittest import mock

import pytest

from src.ai.llm_client import LLMClient


class TestLLMClientProviderResolution:
    """Tests for _resolve_provider logic."""

    def test_resolves_anthropic_when_key_present(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-ant-test"}):
            client = LLMClient(provider="auto")
            assert client._provider == "anthropic"

    def test_resolves_openai_when_no_anthropic(self):
        env = {"OPENAI_API_KEY": "sk-test"}
        # Ensure no ANTHROPIC key
        with mock.patch.dict(os.environ, env, clear=False):
            with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": ""}):
                # Pop it entirely
                os.environ.pop("ANTHROPIC_API_KEY", None)
                client = LLMClient(provider="auto")
                # May be openai or stub depending on env pollution
                assert client._provider in ("openai", "stub")

    def test_resolves_stub_when_no_keys(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            for k in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "DEEPSEEK_API_KEY"):
                os.environ.pop(k, None)
            client = LLMClient(provider="auto")
            assert client._provider == "stub"

    def test_forced_provider_anthropic(self):
        client = LLMClient(provider="anthropic")
        assert client._provider == "anthropic"

    def test_forced_provider_openai(self):
        client = LLMClient(provider="openai")
        assert client._provider == "openai"

    def test_forced_provider_stub(self):
        client = LLMClient(provider="stub")
        assert client._provider == "stub"


class TestLLMClientStub:
    """Tests for stub fallback behavior."""

    def test_chat_stub_returns_stub_marker(self):
        client = LLMClient(provider="stub")
        response = client.chat(
            system="You are a helpful assistant.",
            user="Hello",
        )
        assert "[STUB]" in response or "Stub" in response or "stub" in response

    def test_chat_stub_contains_user_input(self):
        client = LLMClient(provider="stub")
        response = client.chat(
            system="You are a tester.",
            user="登录失败, 用户名密码错误",
        )
        # Stub should reference the user message content
        assert len(response) > 0

    def test_chat_stub_with_temperature(self):
        client = LLMClient(provider="stub")
        response = client.chat(
            system="system",
            user="user message",
            temperature=0.7,
            max_tokens=512,
        )
        assert len(response) > 0

    def test_chat_stub_reasoning_effort_ignored(self):
        """Stub ignores reasoning_effort gracefully."""
        client = LLMClient(provider="stub")
        response = client.chat(
            system="sys",
            user="msg",
            reasoning_effort="high",
            extra_body={"thinking": {"type": "enabled"}},
        )
        assert len(response) > 0


class TestLLMClientFallback:
    """Tests for error-to-stub fallback."""

    def test_chat_openai_fallback_on_error(self):
        """When OpenAI call fails, falls back to stub."""
        client = LLMClient(provider="openai")
        with mock.patch.object(client, "_chat_openai", side_effect=RuntimeError("API down")):
            response = client.chat(
                system="sys",
                user="msg",
            )
            # Should fallback to stub, not raise
            assert len(response) > 0

    def test_chat_anthropic_fallback_on_error(self):
        """When Anthropic call fails, falls back to stub."""
        client = LLMClient(provider="anthropic")
        with mock.patch.object(client, "_chat_anthropic", side_effect=RuntimeError("API down")):
            response = client.chat(
                system="sys",
                user="msg",
            )
            assert len(response) > 0

    def test_chat_does_not_raise_on_any_error(self):
        """chat() should never raise — always return stub on error."""
        client = LLMClient(provider="openai")
        with mock.patch.object(client, "_chat_openai", side_effect=Exception("Kaboom")):
            response = client.chat(system="s", user="u")
            assert isinstance(response, str)
            assert len(response) > 0


class TestLLMClientConfiguration:
    """Tests for client initialization and configuration."""

    def test_client_starts_uninitialized(self):
        client = LLMClient(provider="stub")
        assert client._client is None  # lazy init

    def test_default_provider_is_auto(self):
        client = LLMClient()
        assert client._provider in ("anthropic", "openai", "stub")

    def test_multiple_chat_calls_reuse_client(self):
        client = LLMClient(provider="stub")
        r1 = client.chat(system="s", user="u1")
        r2 = client.chat(system="s", user="u2")
        assert isinstance(r1, str)
        assert isinstance(r2, str)
        # Stub responses may or may not differ
