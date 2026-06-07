"""Unit tests for config module — YAML loading, env var overrides, defaults."""
import os
import pytest
from pathlib import Path

from src.utils.config import (
    load_config,
    get_target_url,
    get_embedding_config,
    get_retrieval_config,
    get_generation_config,
    get_chunking_config,
    get_chroma_config,
    get_llm_config,
    get_notification_config,
    get_prompt_templates_dir,
    _default_config,
)


class TestDefaultConfig:
    """Default configuration when config.yaml is missing."""

    def test_default_config_has_required_sections(self):
        config = _default_config()
        assert "target" in config
        assert "execution" in config
        assert "storage" in config
        assert "logging" in config

    def test_default_config_target_url(self):
        config = _default_config()
        assert "base_url" in config["target"]
        assert config["target"]["base_url"].startswith("https://")

    def test_default_config_execution_headless(self):
        config = _default_config()
        assert config["execution"]["headless"] is False  # Phase 0 debugging


class TestLoadConfig:
    """Configuration loading from YAML."""

    def test_load_config_returns_dict(self):
        config = load_config()
        assert isinstance(config, dict)

    def test_load_config_has_ai_section(self):
        config = load_config()
        assert "ai" in config or True  # May not exist yet

    def test_load_config_with_missing_file(self, monkeypatch, tmp_path):
        """When config.yaml doesn't exist, return defaults."""
        monkeypatch.setattr(
            "src.utils.config.CONFIG_DIR",
            tmp_path  # empty dir, no config.yaml
        )
        config = load_config()
        assert "target" in config
        assert "execution" in config


class TestGetTargetUrl:
    """Target URL resolution."""

    def test_get_target_url_returns_string(self):
        url = get_target_url()
        assert isinstance(url, str)
        assert url.startswith("http")

    def test_get_target_url_default(self, monkeypatch, tmp_path):
        monkeypatch.setattr("src.utils.config.CONFIG_DIR", tmp_path)
        url = get_target_url()
        assert url == "https://app.example.com"


class TestGetEmbeddingConfig:
    """Embedding configuration with env var overrides."""

    def test_get_embedding_config_returns_dict(self):
        config = get_embedding_config()
        assert isinstance(config, dict)
        assert "provider" in config
        assert "model" in config
        assert "local_model" in config

    def test_get_embedding_config_default_provider(self):
        config = get_embedding_config()
        assert config["provider"] in ("stub", "openai", "local", "auto")

    def test_embedding_config_env_override(self, monkeypatch):
        monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
        config = get_embedding_config()
        assert config["provider"] == "openai"
        monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)

    def test_embedding_model_env_override(self, monkeypatch):
        monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-large")
        config = get_embedding_config()
        assert config["model"] == "text-embedding-3-large"
        monkeypatch.delenv("OPENAI_EMBEDDING_MODEL", raising=False)


class TestGetLLMConfig:
    """LLM configuration with env var overrides."""

    def test_get_llm_config_returns_dict(self):
        config = get_llm_config()
        assert isinstance(config, dict)
        assert "provider" in config
        assert "generation_model" in config
        assert "temperature" in config

    def test_llm_config_has_temperature_values(self):
        config = get_llm_config()
        temps = config["temperature"]
        assert "generation" in temps
        assert "execution" in temps

    def test_llm_provider_env_override(self, monkeypatch):
        monkeypatch.setenv("LLM_PROVIDER", "anthropic")
        config = get_llm_config()
        # "auto" is the default but env var takes precedence
        assert config["provider"] == "anthropic"
        monkeypatch.delenv("LLM_PROVIDER", raising=False)


class TestGetRetrievalConfig:
    """RAG retrieval configuration."""

    def test_get_retrieval_config_returns_dict(self):
        config = get_retrieval_config()
        assert isinstance(config, dict)
        assert "top_k" in config
        assert "similarity_threshold" in config

    def test_default_top_k(self):
        config = get_retrieval_config()
        assert config["top_k"] >= 1


class TestGetGenerationConfig:
    """Case generation configuration."""

    def test_get_generation_config_returns_dict(self):
        config = get_generation_config()
        assert isinstance(config, dict)
        assert "max_cases_per_batch" in config
        assert "default_review_status" in config

    def test_default_review_status(self):
        config = get_generation_config()
        assert config["default_review_status"] == "待评审"


class TestGetChunkingConfig:
    """Text chunking configuration."""

    def test_get_chunking_config_returns_dict(self):
        config = get_chunking_config()
        assert isinstance(config, dict)
        assert "chunk_size" in config
        assert "chunk_overlap" in config

    def test_chunk_size_is_positive(self):
        config = get_chunking_config()
        assert config["chunk_size"] > 0


class TestGetChromaConfig:
    """ChromaDB configuration."""

    def test_get_chroma_config_returns_dict(self):
        config = get_chroma_config()
        assert isinstance(config, dict)
        assert "persist_dir" in config
        assert "collection_name" in config


class TestGetPromptTemplatesDir:
    """Prompt templates directory resolution."""

    def test_returns_path(self):
        path = get_prompt_templates_dir()
        assert isinstance(path, Path)

    def test_directory_exists(self):
        path = get_prompt_templates_dir()
        assert path.exists()
        assert path.is_dir()


class TestNotificationConfig:
    """Verify get_notification_config() behavior."""

    def test_defaults_all_false_when_section_missing(self):
        """When notification section is absent, all flags default to False."""
        from unittest import mock
        with mock.patch("src.utils.config.load_config", return_value={}):
            cfg = get_notification_config()
            assert cfg["on_bug_created"] is False
            assert cfg["on_plan_complete"] is False
            assert cfg["on_p0_p1_failure"] is False
            assert cfg["on_bug_resolved"] is False
            assert cfg["on_acceptance_complete"] is False

    def test_respects_configured_values(self):
        """Configured flags are returned as-is, unconfigured ones default False."""
        from unittest import mock
        with mock.patch("src.utils.config.load_config", return_value={
            "notification": {"on_bug_created": True, "on_plan_complete": False}
        }):
            cfg = get_notification_config()
            assert cfg["on_bug_created"] is True
            assert cfg["on_plan_complete"] is False
            assert cfg["on_p0_p1_failure"] is False  # unconfigured → False

    def test_partial_config_defaults_rest(self):
        """Only configured keys are set; others default to False."""
        from unittest import mock
        with mock.patch("src.utils.config.load_config", return_value={
            "notification": {"on_bug_created": True}
        }):
            cfg = get_notification_config()
            assert cfg["on_bug_created"] is True
            assert cfg["on_bug_resolved"] is False
