"""Embedding providers — OpenAI, Local (BGE), and Stub implementations."""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Optional
import hashlib
import json
import os

from loguru import logger


class BaseEmbeddingProvider(ABC):
    """Abstract embedding provider."""

    @abstractmethod
    def embed(self, texts: list[str]) -> list[list[float]]:
        """Generate embeddings for a list of texts.

        Args:
            texts: List of text strings to embed.

        Returns:
            List of embedding vectors, each being a list of floats.
        """
        ...

    @abstractmethod
    def dimension(self) -> int:
        """Return the embedding vector dimension."""
        ...

    def embed_single(self, text: str) -> list[float]:
        """Convenience: embed a single text string."""
        return self.embed([text])[0]


class StubEmbeddingProvider(BaseEmbeddingProvider):
    """Deterministic pseudo-embedding for testing without API keys.

    Uses SHA-256 hash to generate reproducible vectors.
    Follows the stub pattern from self_healing.py's _llm_locate().
    """

    def __init__(self, dim: int = 512):
        self._dim = dim

    def dimension(self) -> int:
        return self._dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            # Use SHA-256 to generate deterministic "embedding"
            h = hashlib.sha256(text.encode('utf-8')).digest()
            # Expand hash to required dimension
            vec: list[float] = []
            for i in range(self._dim):
                byte_val = h[i % len(h)]
                # Normalize to [-1, 1]
                vec.append((byte_val / 127.5) - 1.0)
            vectors.append(vec)
        return vectors


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    """OpenAI text-embedding-3-small provider.

    Requires OPENAI_API_KEY environment variable.
    """

    def __init__(self, model: str = "text-embedding-3-small", api_key: Optional[str] = None):
        self.model = model
        self._api_key = api_key or os.getenv("OPENAI_API_KEY")
        self._client = None
        self._dim = 1536  # text-embedding-3-small dimension

    def dimension(self) -> int:
        return self._dim

    def _ensure_client(self):
        if self._client is None:
            try:
                from openai import OpenAI
                self._client = OpenAI(api_key=self._api_key)
            except ImportError:
                raise ImportError(
                    "openai package is required for OpenAIEmbeddingProvider. "
                    "Install with: pip install openai"
                )

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        self._ensure_client()
        if self._client is None:
            raise RuntimeError("OpenAI client not initialized. Check OPENAI_API_KEY.")

        response = self._client.embeddings.create(
            model=self.model,
            input=texts,
        )
        return [d.embedding for d in response.data]


class LocalEmbeddingProvider(BaseEmbeddingProvider):
    """Local embedding provider using sentence-transformers + BGE-M3.

    Uses BAAI/bge-m3 (1024-dim, multilingual, CPU-friendly).
    Model is lazily loaded on first embed() call (~2GB download).

    Falls back to StubEmbeddingProvider if sentence-transformers is not installed.
    """

    def __init__(self, model_name: str = "BAAI/bge-m3"):
        self._model_name = model_name
        self._model = None
        self._dim = 1024  # BGE-M3 dimension

    def dimension(self) -> int:
        return self._dim

    def _ensure_model(self) -> None:
        """Lazy-load the sentence-transformers model."""
        if self._model is not None:
            return
        try:
            from sentence_transformers import SentenceTransformer
            logger.info(f"Loading local embedding model: {self._model_name} ...")
            self._model = SentenceTransformer(self._model_name)
            # Verify dimension matches expectation
            actual_dim = self._model.get_sentence_embedding_dimension()
            if actual_dim is not None:
                self._dim = actual_dim
            logger.info(f"Local embedding model loaded (dim={self._dim})")
        except ImportError:
            raise ImportError(
                "sentence-transformers package is required for LocalEmbeddingProvider. "
                "Install with: pip install sentence-transformers>=3.0.0"
            )
        except Exception as e:
            logger.warning(f"Failed to load local model '{self._model_name}': {e}")
            raise

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        self._ensure_model()

        # sentence-transformers encode returns numpy array
        embeddings = self._model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        # Convert numpy array to list[list[float]]
        return embeddings.tolist()


# ── Provider Factory ──────────────────────────────────────────

def create_embedding_provider(
    provider: Optional[str] = None,
    model: Optional[str] = None,
    local_model: Optional[str] = None,
) -> BaseEmbeddingProvider:
    """Factory: create an embedding provider from config + environment.

    Provider priority:
    1. Explicit provider argument
    2. EMBEDDING_PROVIDER env var
    3. config.yaml knowledge_base.embedding.provider
    4. Auto-detect: OpenAI (if API key) > local (if installed) > stub

    Args:
        provider: Force a specific provider ('openai', 'local', 'stub').
                  If None or 'auto', auto-detects from env/config.
        model: OpenAI model name override.
        local_model: Local model name override.

    Returns:
        A BaseEmbeddingProvider instance.
    """
    # Resolve provider name from config if not explicitly given
    if provider is None or provider == "auto":
        try:
            from src.utils.config import get_embedding_config
            emb_config = get_embedding_config()
            provider = emb_config.get("provider", "auto")
        except Exception:
            provider = "auto"

    # Apply model overrides from config if not explicitly given
    if model is None or local_model is None:
        try:
            from src.utils.config import get_embedding_config
            emb_config = get_embedding_config()
            if model is None:
                model = emb_config.get("model", "text-embedding-3-small")
            if local_model is None:
                local_model = emb_config.get("local_model", "BAAI/bge-m3")
        except Exception:
            if model is None:
                model = "text-embedding-3-small"
            if local_model is None:
                local_model = "BAAI/bge-m3"

    # Auto-detect if still 'auto'
    if provider == "auto":
        if os.getenv("OPENAI_API_KEY"):
            provider = "openai"
        elif _is_sentence_transformers_available():
            provider = "local"
        else:
            provider = "stub"

    # Create the provider
    if provider == "openai":
        if not os.getenv("OPENAI_API_KEY"):
            logger.warning("OPENAI_API_KEY not set, falling back to stub embedding")
            return StubEmbeddingProvider()
        return OpenAIEmbeddingProvider(model=model)

    elif provider == "local":
        try:
            return LocalEmbeddingProvider(model_name=local_model)
        except (ImportError, Exception) as e:
            logger.warning(f"Local embedding unavailable ({e}), falling back to stub")
            return StubEmbeddingProvider()

    else:  # stub or unknown
        if provider not in ("stub",):
            logger.warning(f"Unknown embedding provider '{provider}', using stub")
        return StubEmbeddingProvider()


def _is_sentence_transformers_available() -> bool:
    """Check if sentence-transformers is installed."""
    try:
        import sentence_transformers  # noqa: F401
        return True
    except ImportError:
        return False
