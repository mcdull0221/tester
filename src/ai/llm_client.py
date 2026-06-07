"""Unified LLM Client — supports Anthropic, OpenAI, with stub fallback.

Eliminates duplicate SDK initialization code previously scattered across
case_generator.py. All LLM-calling code should route through this module.

Stub-first philosophy: without API keys, the platform still runs — all
chat() calls return a deterministic stub marker.
"""
import json
import os
from typing import Optional

from loguru import logger


class LLMClient:
    """Unified LLM client with auto-detection of available providers.

    Provider priority: Anthropic > OpenAI > stub
    Set LLM_PROVIDER env var to force a specific provider.
    """

    def __init__(self, provider: str = "auto"):
        self._provider = self._resolve_provider(provider)
        self._client = None  # lazily initialized

    # ── Public API ────────────────────────────────────────

    def chat(
        self,
        system: str,
        user: str,
        model: Optional[str] = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        reasoning_effort: Optional[str] = None,
        extra_body: Optional[dict] = None,
    ) -> str:
        """Single-turn chat completion. Falls back to stub if no API key.

        Args:
            reasoning_effort: DeepSeek V4 reasoning effort ("high"/"medium"/"low").
            extra_body: Extra JSON body fields (e.g. DeepSeek thinking mode).
        """
        if self._provider == "stub":
            return self._stub_response(user)

        try:
            if self._provider == "anthropic":
                return self._chat_anthropic(system, user, model, temperature, max_tokens)
            elif self._provider == "openai":
                return self._chat_openai(system, user, model, temperature, max_tokens,
                                         reasoning_effort=reasoning_effort,
                                         extra_body=extra_body)
        except Exception as e:
            logger.warning(f"LLM call failed ({self._provider}): {e}")
            return self._stub_response(user)

        return self._stub_response(user)

    # ── Provider Resolution ───────────────────────────────

    def _resolve_provider(self, provider: str) -> str:
        """Determine which provider to use based on config and available keys."""
        if provider != "auto":
            return provider

        if os.getenv("ANTHROPIC_API_KEY"):
            return "anthropic"
        if os.getenv("OPENAI_API_KEY"):
            return "openai"
        return "stub"

    # ── Anthropic ──────────────────────────────────────────

    def _chat_anthropic(
        self,
        system: str,
        user: str,
        model: Optional[str],
        temperature: float,
        max_tokens: int,
    ) -> str:
        model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        try:
            from anthropic import Anthropic
        except ImportError:
            raise RuntimeError(
                "anthropic package not installed. Run: pip install anthropic>=0.50.0"
            )

        base_url = os.getenv("ANTHROPIC_BASE_URL", None)
        api_key = os.getenv("ANTHROPIC_API_KEY", "")
        client = Anthropic(
            api_key=api_key,
            **({"base_url": base_url} if base_url else {}),
        )
        response = client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        if response.content:
            return response.content[0].text
        return ""

    # ── OpenAI ─────────────────────────────────────────────

    def _chat_openai(
        self,
        system: str,
        user: str,
        model: Optional[str],
        temperature: float,
        max_tokens: int,
        reasoning_effort: Optional[str] = None,
        extra_body: Optional[dict] = None,
    ) -> str:
        model = model or os.getenv("OPENAI_MODEL", "gpt-4o")
        try:
            from openai import OpenAI
        except ImportError:
            raise RuntimeError(
                "openai package not installed. Run: pip install openai>=1.50.0"
            )

        base_url = os.getenv("OPENAI_BASE_URL", None)
        client = OpenAI(
            api_key=os.getenv("OPENAI_API_KEY", ""),
            **({"base_url": base_url} if base_url else {}),
        )

        # Build kwargs, auto-enable DeepSeek thinking for deepseek-v4-pro
        kwargs: dict = {
            "model": model,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }

        # DeepSeek V4 reasoning mode
        is_deepseek = base_url and "deepseek" in base_url.lower()
        if is_deepseek and "v4" in model.lower():
            if reasoning_effort:
                kwargs["reasoning_effort"] = reasoning_effort
            elif extra_body is None:
                # Default: enable thinking mode for v4 models
                kwargs["extra_body"] = {"thinking": {"type": "enabled"}}
            else:
                kwargs["extra_body"] = extra_body

        response = client.chat.completions.create(**kwargs)
        return response.choices[0].message.content or ""

    # ── Stub ───────────────────────────────────────────────

    def _stub_response(self, _prompt: str) -> str:
        """Return a marker indicating stub mode is active."""
        return json.dumps({
            "note": "stub_llm_no_api_key",
            "message": "No LLM API key configured. Set ANTHROPIC_API_KEY or OPENAI_API_KEY.",
        })


def create_llm_client(provider: Optional[str] = None) -> LLMClient:
    """Factory: create an LLM client from config + environment.

    Uses get_llm_config() from config module if no explicit provider given.
    """
    if provider is None:
        try:
            from src.utils.config import get_llm_config
            config = get_llm_config()
            provider = config.get("provider", "auto")
        except Exception:
            provider = "auto"
    return LLMClient(provider=provider)
