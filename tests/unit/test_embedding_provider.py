"""Unit tests for embedding providers."""
import pytest

from src.knowledge.embedding_provider import (
    StubEmbeddingProvider,
    BaseEmbeddingProvider,
)


class TestStubEmbeddingProvider:
    """Stub embedding provider — deterministic pseudo-vectors."""

    def test_dimension(self):
        embedder = StubEmbeddingProvider(dim=256)
        assert embedder.dimension() == 256

    def test_embed_single(self):
        embedder = StubEmbeddingProvider(dim=128)
        vec = embedder.embed_single("hello")
        assert len(vec) == 128
        assert all(-1.0 <= v <= 1.0 for v in vec)

    def test_embed_multiple(self):
        embedder = StubEmbeddingProvider(dim=64)
        vecs = embedder.embed(["hello", "world"])
        assert len(vecs) == 2
        assert all(len(v) == 64 for v in vecs)

    def test_deterministic(self):
        """Same text should produce the same embedding."""
        embedder = StubEmbeddingProvider()
        v1 = embedder.embed_single("test text")
        v2 = embedder.embed_single("test text")
        assert v1 == v2

    def test_different_texts_different_vectors(self):
        """Different texts should produce different embeddings."""
        embedder = StubEmbeddingProvider(dim=64)
        v1 = embedder.embed_single("hello")
        v2 = embedder.embed_single("world")
        assert v1 != v2

    def test_empty_list(self):
        embedder = StubEmbeddingProvider()
        vecs = embedder.embed([])
        assert vecs == []


class TestBaseEmbeddingProvider:
    """Abstract base class behavior."""

    def test_embed_single_delegates_to_embed(self):
        """embed_single should call embed internally."""
        embedder = StubEmbeddingProvider(dim=32)
        v1 = embedder.embed_single("test")
        v2 = embedder.embed(["test"])[0]
        assert v1 == v2


class TestProviderFactory:
    """Tests for create_embedding_provider factory function."""

    def test_create_stub_explicit(self):
        from src.knowledge.embedding_provider import create_embedding_provider, StubEmbeddingProvider
        provider = create_embedding_provider(provider="stub")
        assert isinstance(provider, StubEmbeddingProvider)

    def test_create_openai_explicit_no_key_does_not_fall_back(self):
        """Explicit openai provider is created regardless of API key presence.
        The factory returns OpenAIEmbeddingProvider; the API key check
        only happens during auto-detection or warn-and-fallback logic.
        """
        from unittest import mock
        import os
        from src.knowledge.embedding_provider import create_embedding_provider, OpenAIEmbeddingProvider
        with mock.patch.dict(os.environ, {}, clear=True):
            for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
                os.environ.pop(k, None)
            provider = create_embedding_provider(provider="openai")
            # Factory returns OpenAIEmbeddingProvider; actual API key validated on embed()
            assert isinstance(provider, OpenAIEmbeddingProvider)

    def test_create_with_auto_detection(self):
        """auto provider should not crash."""
        from src.knowledge.embedding_provider import create_embedding_provider
        provider = create_embedding_provider(provider="auto")
        assert provider is not None
        assert provider.dimension() > 0

    def test_create_default_provider(self):
        """No args should use auto-detection."""
        from src.knowledge.embedding_provider import create_embedding_provider
        provider = create_embedding_provider()
        assert provider is not None
        assert provider.dimension() > 0

    def test_create_local_provider_instance(self):
        """Local provider is created successfully (lazy-loads model on first embed)."""
        from src.knowledge.embedding_provider import create_embedding_provider, LocalEmbeddingProvider
        provider = create_embedding_provider(provider="local")
        # LocalEmbeddingProvider is created; model loads lazily on embed()
        assert isinstance(provider, LocalEmbeddingProvider)
        assert provider.dimension() == 1024

    def test_create_with_model_override(self):
        from src.knowledge.embedding_provider import create_embedding_provider, StubEmbeddingProvider
        provider = create_embedding_provider(
            provider="stub",
            model="custom-model",
            local_model="custom-local",
        )
        assert isinstance(provider, StubEmbeddingProvider)

    def test_create_unknown_provider_falls_back(self):
        from src.knowledge.embedding_provider import create_embedding_provider, StubEmbeddingProvider
        provider = create_embedding_provider(provider="unknown_provider_xyz")
        assert isinstance(provider, StubEmbeddingProvider)


class TestOpenAIEmbeddingProvider:
    """Tests for OpenAIEmbeddingProvider."""

    def test_init_default_model(self):
        from src.knowledge.embedding_provider import OpenAIEmbeddingProvider
        provider = OpenAIEmbeddingProvider()
        assert provider.model == "text-embedding-3-small"
        assert provider.dimension() == 1536

    def test_init_custom_model(self):
        from src.knowledge.embedding_provider import OpenAIEmbeddingProvider
        provider = OpenAIEmbeddingProvider(model="text-embedding-ada-002")
        assert provider.model == "text-embedding-ada-002"

    def test_init_with_explicit_api_key(self):
        from src.knowledge.embedding_provider import OpenAIEmbeddingProvider
        provider = OpenAIEmbeddingProvider(api_key="sk-custom")
        assert provider._api_key == "sk-custom"

    def test_embed_empty_list(self):
        from src.knowledge.embedding_provider import OpenAIEmbeddingProvider
        provider = OpenAIEmbeddingProvider()
        result = provider.embed([])
        assert result == []

    def test_dimension_constant(self):
        from src.knowledge.embedding_provider import OpenAIEmbeddingProvider
        provider = OpenAIEmbeddingProvider()
        # Multiple calls should return the same dimension
        assert provider.dimension() == 1536
        assert provider.dimension() == 1536

    def test_client_lazy_initialization(self):
        from src.knowledge.embedding_provider import OpenAIEmbeddingProvider
        provider = OpenAIEmbeddingProvider()
        assert provider._client is None  # Not initialized yet

    def test_ensure_client_handles_missing_openai_package(self):
        """When openai package is not installed, _ensure_client raises ImportError."""
        from unittest import mock
        import sys
        from src.knowledge.embedding_provider import OpenAIEmbeddingProvider
        provider = OpenAIEmbeddingProvider()
        # Simulate openai not being importable
        with mock.patch.dict(sys.modules, {"openai": None}):
            with pytest.raises(ImportError, match="openai"):
                provider._ensure_client()


class TestLocalEmbeddingProvider:
    """Tests for LocalEmbeddingProvider."""

    def test_init_default_model(self):
        from src.knowledge.embedding_provider import LocalEmbeddingProvider
        provider = LocalEmbeddingProvider()
        assert provider._model_name == "BAAI/bge-m3"
        assert provider.dimension() == 1024

    def test_init_custom_model(self):
        from src.knowledge.embedding_provider import LocalEmbeddingProvider
        provider = LocalEmbeddingProvider(model_name="custom/model")
        assert provider._model_name == "custom/model"

    def test_embed_empty_list(self):
        from src.knowledge.embedding_provider import LocalEmbeddingProvider
        provider = LocalEmbeddingProvider()
        result = provider.embed([])
        assert result == []

    def test_ensure_model_not_installed(self):
        """When sentence-transformers is not installed, raises ImportError."""
        from unittest import mock
        import sys
        from src.knowledge.embedding_provider import LocalEmbeddingProvider
        provider = LocalEmbeddingProvider()
        # Simulate sentence_transformers not being importable
        with mock.patch.dict(sys.modules, {"sentence_transformers": None}):
            with pytest.raises(ImportError, match="sentence-transformers"):
                provider._ensure_model()


class TestIsSentenceTransformersAvailable:
    """Tests for the _is_sentence_transformers_available helper."""

    def test_returns_bool(self):
        from src.knowledge.embedding_provider import _is_sentence_transformers_available
        result = _is_sentence_transformers_available()
        assert isinstance(result, bool)
