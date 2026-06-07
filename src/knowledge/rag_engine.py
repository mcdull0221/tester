"""RAG retrieval engine — 4-layer hybrid search over knowledge base."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Optional
import re

from src.knowledge.knowledge_store import KnowledgeStore


@dataclass
class SearchResult:
    """A single retrieval result with relevance metadata."""

    chunk_id: str
    content: str
    doc_id: str = ""
    doc_title: str = ""
    distance: float = 0.0         # Cosine distance (lower = more similar)
    bm25_score: float = 0.0       # BM25 keyword score (higher = more relevant)
    hybrid_score: float = 0.0     # Combined score (higher = more relevant)

    @property
    def similarity(self) -> float:
        """Convert distance to similarity score (1 - distance)."""
        return max(0.0, 1.0 - self.distance)


class RAGEngine:
    """4-layer RAG retrieval engine.

    Layer 1: requirement_id exact filter (when querying for a specific requirement)
    Layer 2: metadata filter (doc_type, project, etc.)
    Layer 3: vector similarity search (ChromaDB cosine distance)
    Layer 4: BM25 keyword re-ranking (hybrid score)

    Usage:
        engine = RAGEngine(knowledge_store)
        results = engine.search("用户登录流程", top_k=5)
    """

    def __init__(
        self,
        knowledge_store: KnowledgeStore,
        top_k: int = 8,
        similarity_threshold: float = 0.65,
        bm25_weight: float = 0.3,
    ):
        self._store = knowledge_store
        self.top_k = top_k
        self.similarity_threshold = similarity_threshold
        self.bm25_weight = bm25_weight
        self._bm25_cache: dict[str, object] = {}  # Lazy-loaded per collection

    # ── Public API ──────────────────────────────────────

    def search(
        self,
        query: str,
        top_k: Optional[int] = None,
        requirement_id: Optional[str] = None,
        metadata_filter: Optional[dict] = None,
        module_name: Optional[str] = None,
    ) -> list[SearchResult]:
        """Execute 4-layer retrieval.

        Args:
            query: Natural language search query.
            top_k: Number of results to return (overrides default).
            requirement_id: Exact requirement ID filter (Layer 1).
            metadata_filter: Additional metadata filters (Layer 2).
            module_name: Module name to expand query context.

        Returns:
            Ranked list of SearchResult objects.
        """
        k = top_k or self.top_k
        # Fetch more from vector search to have enough for re-ranking
        fetch_k = max(k * 2, 20)

        # Layer 1+2: Build ChromaDB filter
        where = None
        if requirement_id or metadata_filter:
            where = {}
            if requirement_id:
                where["requirement_id"] = requirement_id
            if metadata_filter:
                where.update(metadata_filter)

        # Expand query with module context
        expanded_query = query
        if module_name:
            expanded_query = f"{module_name}: {query}"

        # Layer 3: Vector similarity search
        raw_results = self._store.search(
            query=expanded_query,
            top_k=fetch_k,
            where=where,
        )

        # Convert to SearchResult
        results = []
        for r in raw_results:
            distance = r.get("distance", 0.0)
            # Filter by similarity threshold
            if 1.0 - distance < self.similarity_threshold:
                continue
            metadata = r.get("metadata", {})
            results.append(SearchResult(
                chunk_id=r["chunk_id"],
                content=r["content"],
                doc_id=metadata.get("doc_id", ""),
                doc_title=metadata.get("doc_title", ""),
                distance=distance,
            ))

        # Layer 4: BM25 re-ranking
        if results and self.bm25_weight > 0:
            results = self._bm25_rerank(query, results)

        # Sort by hybrid score descending (higher = more relevant)
        results.sort(key=lambda x: x.hybrid_score, reverse=True)

        return results[:k]

    def search_for_generation(
        self,
        module_name: str,
        top_k: int = 8,
    ) -> list[SearchResult]:
        """Convenience method: search for case generation context.

        Expands the query with module-specific keywords.
        """
        # Build a richer query for case generation
        query_parts = [
            module_name,
            "测试用例",
            "功能需求",
            "操作步骤",
            "预期结果",
            "界面交互",
        ]
        query = " ".join(query_parts)
        return self.search(query=query, top_k=top_k, module_name=module_name)

    def close(self) -> None:
        """Close the underlying knowledge store connection."""
        if hasattr(self._store, "close"):
            self._store.close()

    # ── BM25 Re-ranking ─────────────────────────────────

    def _bm25_rerank(self, query: str, results: list[SearchResult]) -> list[SearchResult]:
        """Re-rank results using BM25 keyword matching.

        BM25 rewards documents that contain exact query terms.
        The hybrid score combines vector similarity and BM25 score.
        """
        try:
            from rank_bm25 import BM25Okapi
        except ImportError:
            # Fallback: simple keyword matching
            return self._simple_keyword_rerank(query, results)

        # Tokenize: simple whitespace + Chinese character splitting
        def tokenize(text: str) -> list[str]:
            # Split on whitespace and also split Chinese characters
            tokens = []
            for part in text.split():
                # Split mixed Chinese/English
                sub = re.findall(r'[一-鿿]+|[a-zA-Z0-9]+|[^\s]', part)
                tokens.extend([t.lower() for t in sub if t])
            return tokens

        corpus = [r.content for r in results]
        tokenized_corpus = [tokenize(doc) for doc in corpus]
        tokenized_query = tokenize(query)

        if not tokenized_query or not any(tokenized_corpus):
            return results

        bm25 = BM25Okapi(tokenized_corpus)
        bm25_scores = bm25.get_scores(tokenized_query)

        # Normalize BM25 scores to [0, 1]
        max_bm25 = max(bm25_scores) if max(bm25_scores) > 0 else 1.0

        for i, result in enumerate(results):
            result.bm25_score = bm25_scores[i] / max_bm25
            # Hybrid score: weighted combination
            result.hybrid_score = (
                (1.0 - self.bm25_weight) * result.similarity +
                self.bm25_weight * result.bm25_score
            )

        return results

    def _simple_keyword_rerank(self, query: str, results: list[SearchResult]) -> list[SearchResult]:
        """Simple keyword-based re-ranking when BM25 is unavailable."""
        query_terms = set(query.lower().split())
        for result in results:
            content_lower = result.content.lower()
            # Count term matches
            matches = sum(1 for term in query_terms if term in content_lower)
            # Also check Chinese substring matches
            for char in query:
                if '一' <= char <= '鿿' and char in result.content:
                    matches += 1
            result.bm25_score = min(matches / max(len(query_terms), 1), 1.0)
            result.hybrid_score = (
                (1.0 - self.bm25_weight) * result.similarity +
                self.bm25_weight * result.bm25_score
            )
        return results
