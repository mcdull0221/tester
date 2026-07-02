"""RuleEngine — 从探索轨迹中提取规则 + 检索规则注入策略。

Phase 3: BM25 文本检索 + 关键词提取。
Phase 4: 轻量级语义相似度（字符 n-gram 重叠，无需外部依赖）。
"""
from __future__ import annotations
import json
import re
from collections import defaultdict, Counter
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.storage.experience_store import ExperienceStore
    from src.storage.knowledge_graph_store import KnowledgeGraphStore


# Chinese + English stop words (high frequency, low information)
_STOP_WORDS = {
    # Chinese
    "的", "了", "在", "是", "我", "有", "和", "就", "不", "人", "都", "一",
    "一个", "上", "也", "很", "到", "说", "要", "去", "你", "会", "着",
    "没有", "看", "好", "自己", "这", "他", "她", "它", "们", "那",
    "被", "从", "把", "让", "用", "对", "以", "为", "与", "或", "及",
    # English
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "shall", "can", "to", "of", "in", "for",
    "on", "with", "at", "by", "from", "as", "into", "about", "between",
    "through", "during", "before", "after", "above", "below", "and", "but",
    "or", "nor", "not", "so", "yet", "both", "either", "neither", "each",
    "every", "all", "any", "few", "more", "most", "other", "some", "such",
    "no", "only", "own", "same", "than", "too", "very", "just", "that",
    "this", "these", "those", "it", "its", "he", "she", "they", "them",
}


def extract_keywords(text: str) -> str:
    """Extract keywords from Chinese/English text for search indexing.

    Returns comma-separated keywords.
    """
    if not text:
        return ""
    # Split on non-alphanumeric/non-CJK boundaries
    tokens = re.findall(r'[\u4e00-\u9fff]+|[a-zA-Z]+|\d+', text)
    # Filter stop words and short tokens
    keywords = [
        t.lower() for t in tokens
        if t not in _STOP_WORDS and len(t) >= 1
    ]
    # Deduplicate while preserving order
    seen = set()
    unique = []
    for k in keywords:
        if k not in seen:
            seen.add(k)
            unique.append(k)
    return ",".join(unique[:20])


def _char_ngrams(text: str, n: int = 2) -> Counter:
    """Extract character n-grams from text for similarity comparison."""
    text = text.lower().strip()
    if len(text) < n:
        return Counter([text])
    return Counter(text[i:i+n] for i in range(len(text) - n + 1))


def semantic_similarity(text_a: str, text_b: str) -> float:
    """Compute semantic similarity between two texts using character n-gram overlap.

    Returns 0.0 (no overlap) to 1.0 (identical).
    Works for both Chinese and English without external dependencies.
    """
    if not text_a or not text_b:
        return 0.0
    ngrams_a = _char_ngrams(text_a)
    ngrams_b = _char_ngrams(text_b)
    if not ngrams_a or not ngrams_b:
        return 0.0
    # Cosine similarity over n-gram vectors
    intersection = set(ngrams_a.keys()) & set(ngrams_b.keys())
    dot = sum(ngrams_a[k] * ngrams_b[k] for k in intersection)
    mag_a = sum(v * v for v in ngrams_a.values()) ** 0.5
    mag_b = sum(v * v for v in ngrams_b.values()) ** 0.5
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return round(dot / (mag_a * mag_b), 4)


class RuleEngine:
    """Extract reusable rules from exploration trajectories and inject into strategy."""

    def __init__(self, experience_store: ExperienceStore,
                 knowledge_store: KnowledgeGraphStore, platform: str = "web"):
        self._exp = experience_store
        self._kg = knowledge_store
        self._platform = platform

    def extract_rules_from_path(self, path_id: str) -> list[dict]:
        """Analyze a completed exploration path and extract reusable rules."""
        rows = self._kg._conn.execute(
            """SELECT * FROM exploration_steps
               WHERE path_id = ? AND success = 1
               ORDER BY step_number""",
            (path_id,),
        ).fetchall()
        if not rows:
            return []

        action_groups = defaultdict(list)
        for row in rows:
            row_dict = dict(row)
            action_groups[row_dict.get("action", "unknown")].append(row_dict)

        rules = []
        for action_type, steps in action_groups.items():
            if len(steps) < 2:
                continue

            instructions = [s.get("element_text", "") for s in steps if s.get("element_text")]
            if not instructions:
                continue

            seq = []
            for instr in instructions[:6]:
                seq.append({
                    "instruction": instr,
                    "success_rate": 1.0,
                    "count": len(steps),
                })

            urls = set(s.get("from_url", "") for s in steps if s.get("from_url"))
            page_pattern = self._guess_page_type(urls)

            description = " → ".join(instructions[:4])
            keywords = extract_keywords(description)

            rule_id = self._exp.save_rule(
                rule_type="action_sequence",
                page_pattern=page_pattern,
                description=description,
                action_sequence=json.dumps(seq, ensure_ascii=False),
                source_paths=path_id,
                keywords=keywords,
                platform=self._platform,
            )
            rules.append({
                "id": rule_id,
                "page_pattern": page_pattern,
                "description": description,
                "action_sequence": seq,
                "keywords": keywords,
            })

        return rules

    def retrieve_rules(self, page_type: str, url: str = "") -> list[dict]:
        """Retrieve rules: page_type match + BM25 text + semantic similarity."""
        # 1. Exact page_type match
        by_type = self._exp.get_rules_for_page(page_type, platform=self._platform, limit=3)

        # 2. BM25 text search
        query = f"{page_type} {url}"
        by_text = self._exp.search_rules(query, limit=3, platform=self._platform)

        # 3. Semantic similarity search
        by_semantic = self._exp.search_rules_semantic(query, limit=3, platform=self._platform)

        # 4. Merge all results (deduplicate by id)
        seen_ids = set()
        merged = []
        for r in by_type + by_text + by_semantic:
            rid = r.get("id")
            if rid and rid not in seen_ids:
                seen_ids.add(rid)
                merged.append(r)
        return merged[:5]

    def build_context_for_strategy(self, page_type: str, url: str = "") -> str:
        """Build a context string for strategy injection."""
        rules = self.retrieve_rules(page_type, url)
        if not rules:
            return ""
        lines = ["历史最佳实践："]
        for r in rules[:3]:
            rate = r.get("success_rate", 0)
            rate_str = f"{rate:.0%}" if rate > 0 else "新规则"
            desc = r.get("description", "")
            keywords = r.get("keywords", "")
            keyword_hint = f" [关键词: {keywords[:30]}]" if keywords else ""
            lines.append(f"- {desc} (成功率 {rate_str}){keyword_hint}")
        return "\n".join(lines)

    def _guess_page_type(self, urls: set[str]) -> str:
        """Guess page type from URL patterns."""
        url_str = " ".join(urls).lower()
        if "list" in url_str:
            return "list_page"
        if "detail" in url_str:
            return "detail_page"
        if "form" in url_str or "create" in url_str or "edit" in url_str:
            return "form_page"
        if "login" in url_str:
            return "login_page"
        return "unknown_page"
