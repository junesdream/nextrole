"""Hybrid search: BM25 (keywords) + vector search, merged with Reciprocal Rank Fusion."""
import re
from dataclasses import dataclass

from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from nextrole.rag import retriever

CANDIDATES = 20  # results per method before merging
RRF_K = 60       # standard RRF constant; damps the weight of the top ranks


def tokenize(text: str) -> list[str]:
    """Lowercase, split on non-alphanumeric characters, drop empty tokens."""
    return [token for token in re.split(r"[^a-z0-9]+", text.lower()) if token]


def rrf_scores(rankings: list[list[str]], k: int = RRF_K) -> dict[str, float]:
    """RRF score per id: sum of 1 / (k + rank), rank starts at 1."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        # dict.fromkeys drops repeats, so an id counts once per list
        for rank, item in enumerate(dict.fromkeys(ranking), start=1):
            scores[item] = scores.get(item, 0.0) + 1 / (k + rank)
    return scores


def rrf_merge(rankings: list[list[str]], k: int = RRF_K) -> list[str]:
    """Merge ranked id lists with Reciprocal Rank Fusion, best first.

    Ties keep the order of first appearance (lists in order, then rank).
    """
    scores = rrf_scores(rankings, k)
    # sorted() is stable, so equal scores stay in first-appearance order
    return sorted(scores, key=scores.get, reverse=True)


@dataclass
class _BM25Index:
    bm25: BM25Okapi | None  # None if the collection is empty
    docs: list[Document]
    count: int  # collection size when built


# collection name -> index; built lazily on first use, kept in memory
_indexes: dict[str, _BM25Index] = {}


def get_bm25_index(collection_name: str) -> _BM25Index:
    store = retriever.get_store(collection_name)
    count = store._collection.count()
    # Rebuild when the size changed (live_postings grows with every live update)
    if collection_name not in _indexes or _indexes[collection_name].count != count:
        # Local Chroma read, no API call
        data = store.get(include=["documents", "metadatas"])
        docs = [
            Document(id=doc_id, page_content=text or "", metadata=metadata or {})
            for doc_id, text, metadata in zip(data["ids"], data["documents"], data["metadatas"])
        ]
        # BM25Okapi fails on an empty corpus
        bm25 = BM25Okapi([tokenize(d.page_content) for d in docs]) if docs else None
        _indexes[collection_name] = _BM25Index(bm25, docs, count)
    return _indexes[collection_name]


def _matches(metadata: dict, metadata_filter: dict | None) -> bool:
    """Simple equality filter like {"esco_label": "..."} (also {"key": {"$eq": value}})."""
    if not metadata_filter:
        return True
    for key, value in metadata_filter.items():
        if isinstance(value, dict) and "$eq" in value:
            value = value["$eq"]
        if metadata.get(key) != value:
            return False
    return True


def bm25_search(
    collection_name: str,
    query: str,
    k: int = CANDIDATES,
    metadata_filter: dict | None = None,
) -> list[tuple[Document, float]]:
    """Top k docs by BM25 score (bigger = better), only docs that match the filter."""
    index = get_bm25_index(collection_name)
    tokens = tokenize(query)
    if index.bm25 is None or not tokens:
        return []
    scores = index.bm25.get_scores(tokens)
    candidates = [
        (doc, float(score))
        for doc, score in zip(index.docs, scores)
        if score > 0 and _matches(doc.metadata, metadata_filter)
    ]
    candidates.sort(key=lambda pair: pair[1], reverse=True)
    return candidates[:k]


def hybrid_search(
    collection_name: str,
    query: str,
    k: int = 4,
    metadata_filter: dict | None = None,
) -> list[tuple[Document, float]]:
    """Vector top 20 + BM25 top 20, merged with RRF; returns the top k.

    The score is the RRF score (bigger = better), NOT a Chroma distance.
    """
    n = max(CANDIDATES, k)
    vector_hits = retriever.search(collection_name, query, n, metadata_filter)
    bm25_hits = bm25_search(collection_name, query, n, metadata_filter)

    docs: dict[str, Document] = {}
    rankings = []
    for hits in (vector_hits, bm25_hits):
        ids = []
        for doc, _ in hits:
            doc_id = doc.id or doc.page_content  # Chroma id; content as fallback
            docs.setdefault(doc_id, doc)
            ids.append(doc_id)
        rankings.append(ids)

    scores = rrf_scores(rankings)
    return [(docs[doc_id], scores[doc_id]) for doc_id in rrf_merge(rankings)[:k]]
