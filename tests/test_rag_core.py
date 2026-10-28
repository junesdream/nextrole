"""Unit tests for the RAG core: retriever, query translation, hybrid search, occupation vote, ESCO mapping.

No API calls and no real Chroma DB: stores, embeddings and the LLM are fakes set with monkeypatch.
"""
from collections import Counter

import pandas as pd
import pytest
from langchain_core.documents import Document

from nextrole import config
from nextrole.prompts import QUERY_TRANSLATION_SYSTEM
from nextrole.rag import hybrid, query_translation, retriever
from nextrole.rag.query_translation import QueryPlan, multi_query_search, plan_query
from nextrole.resilience import rate_limit_error
from nextrole.tools import esco_mapping, occupation

WEB = "Web and multimedia developers"
SYSTEMS = "Systems analysts"
DB = "Database designers and administrators"


def doc(text: str, doc_id: str | None = None, **metadata) -> Document:
    return Document(id=doc_id, page_content=text, metadata=metadata)


# --- 1. retriever.search ---

class FakeVectorStore:
    """similarity_search_with_score with fixed hits; records the arguments."""

    def __init__(self, hits: list[tuple[Document, float]] | Exception) -> None:
        self.hits = hits
        self.calls: list[dict] = []

    def similarity_search_with_score(self, query, k=4, filter=None):
        self.calls.append({"query": query, "k": k, "filter": filter})
        if isinstance(self.hits, Exception):
            raise self.hits
        return self.hits


def test_search_passes_k_and_filter_and_returns_hits_with_scores(monkeypatch):
    hits = [(doc("Ad 1", ad_id=1, esco_label=WEB), 0.21), (doc("Ad 2", ad_id=2, esco_label=WEB), 0.34)]
    store = FakeVectorStore(hits)
    names = []
    monkeypatch.setattr(retriever, "get_store", lambda name: names.append(name) or store)

    result = retriever.search("job_postings_full", "Web developer", k=2, metadata_filter={"esco_label": WEB})

    assert names == ["job_postings_full"]
    assert store.calls == [{"query": "Web developer", "k": 2, "filter": {"esco_label": WEB}}]
    assert [(d.metadata["ad_id"], score) for d, score in result] == [(1, 0.21), (2, 0.34)]


def test_search_without_filter_passes_none(monkeypatch):
    store = FakeVectorStore([])
    monkeypatch.setattr(retriever, "get_store", lambda name: store)
    assert retriever.search("skills", "Python") == []
    assert store.calls == [{"query": "Python", "k": 4, "filter": None}]


def test_search_api_error_becomes_runtime_error(monkeypatch):
    monkeypatch.setattr(retriever, "get_store", lambda name: FakeVectorStore(rate_limit_error()))
    with pytest.raises(RuntimeError, match="Embedding API call failed"):
        retriever.search("skills", "Python")


# --- 2. Query translation ---

PLAN = QueryPlan(
    language="de",
    english_query="Which skills does a web developer need?",
    variants=["web developer skills", "frontend developer requirements", "skills for web programming"],
)


def test_plan_query_returns_english_query_and_three_variants(monkeypatch):
    calls = []

    def fake_structured(schema, messages, run_config, step):
        calls.append((schema, messages, step))
        return PLAN.model_copy()

    monkeypatch.setattr(query_translation, "invoke_structured", fake_structured)
    plan = plan_query("Welche Skills brauche ich als Webentwickler?")

    assert plan.language == "de"
    assert plan.english_query == "Which skills does a web developer need?"
    assert len(plan.variants) == 3
    [(schema, messages, step)] = calls
    assert schema is QueryPlan and step == "plan_query"
    # The question goes into the user message, the instructions into the system message
    assert messages[0].content == QUERY_TRANSLATION_SYSTEM
    assert messages[1].content == "Welche Skills brauche ich als Webentwickler?"


def test_plan_query_unsupported_language_falls_back_to_english(monkeypatch):
    monkeypatch.setattr(query_translation, "invoke_structured",
                        lambda *args: PLAN.model_copy(update={"language": "pt"}))
    assert plan_query("Quais habilidades preciso?").language == "en"


@pytest.mark.parametrize("question", ["", "   "])
def test_plan_query_rejects_an_empty_question_without_llm_call(monkeypatch, question):
    monkeypatch.setattr(query_translation, "invoke_structured", lambda *args: pytest.fail("no LLM call expected"))
    with pytest.raises(ValueError):
        plan_query(question)


@pytest.fixture
def fake_plan(monkeypatch):
    monkeypatch.setattr(query_translation, "plan_query", lambda question, run_config=None: PLAN)


def scripted_search(results: dict[str, list[tuple[Document, float]]], calls: list):
    """search(name, query, k, metadata_filter) -> the hits scripted for this query."""
    def search(name, query, k=4, metadata_filter=None):
        calls.append((name, query, k, metadata_filter))
        return results.get(query, [])
    return search


def test_multi_query_search_runs_every_query_and_keeps_the_best_distance(monkeypatch, fake_plan):
    a, b, c = doc("Ad A", ad_id=1, esco_label=WEB), doc("Ad B", ad_id=2, esco_label=WEB), doc("Ad C", ad_id=3, esco_label=SYSTEMS)
    calls = []
    monkeypatch.setattr(query_translation.retriever, "search", scripted_search({
        PLAN.english_query: [(a, 0.50), (b, 0.40)],
        PLAN.variants[0]: [(a, 0.20)],  # better distance for A
        PLAN.variants[1]: [(b, 0.45), (c, 0.60)],  # worse distance for B: the 0.40 stays
    }, calls))

    plan, hits = multi_query_search(config.COLLECTION_JOBS_FULL, "Welche Skills?", k=3,
                                    metadata_filter={"esco_label": WEB})

    assert plan is PLAN
    assert [q for _, q, _, _ in calls] == [PLAN.english_query, *PLAN.variants]
    assert all(f == {"esco_label": WEB} and k == 3 for _, _, k, f in calls)
    # One entry per chunk, best (lowest) distance, sorted best first
    assert [(d.page_content, score) for d, score in hits] == [("Ad A", 0.20), ("Ad B", 0.40), ("Ad C", 0.60)]


def test_multi_query_search_keeps_one_hit_per_ad_for_chunks(monkeypatch, fake_plan):
    # job_postings has several chunks per ad: merged by ad_id, the best chunk wins
    chunk1, chunk2 = doc("Ad 5, chunk 1", ad_id=5, esco_label=WEB), doc("Ad 5, chunk 2", ad_id=5, esco_label=WEB)
    other = doc("Ad 6", ad_id=6, esco_label=WEB)
    monkeypatch.setattr(query_translation.retriever, "search", scripted_search({
        PLAN.english_query: [(chunk1, 0.30), (other, 0.35)],
        PLAN.variants[2]: [(chunk2, 0.10)],
    }, []))

    _, hits = multi_query_search(config.COLLECTION_JOBS, "Welche Skills?", k=4)

    assert [(d.page_content, score) for d, score in hits] == [("Ad 5, chunk 2", 0.10), ("Ad 6", 0.35)]


def test_multi_query_search_hybrid_keeps_the_highest_score(monkeypatch, fake_plan):
    a, b = doc("Ad A", ad_id=1, esco_label=WEB), doc("Ad B", ad_id=2, esco_label=WEB)
    monkeypatch.setattr(query_translation, "hybrid_search", scripted_search({
        PLAN.english_query: [(a, 0.020), (b, 0.030)],
        PLAN.variants[0]: [(a, 0.032)],  # RRF: bigger is better, so this one counts
    }, []))

    _, hits = multi_query_search(config.COLLECTION_JOBS_FULL, "Welche Skills?", hybrid=True)

    assert [(d.page_content, score) for d, score in hits] == [("Ad A", 0.032), ("Ad B", 0.030)]


def test_multi_query_search_keeps_the_top_k_per_collection_in_order(monkeypatch, fake_plan):
    jobset = [(doc(f"JobSet {i}", ad_id=i, esco_label=WEB), 0.1 * i) for i in range(1, 4)]
    live = [(doc("Live ad", slug="a", source="arbeitnow"), 0.9)]
    by_collection = {config.COLLECTION_JOBS_FULL: jobset, config.COLLECTION_LIVE: live}
    monkeypatch.setattr(query_translation.retriever, "search",
                        lambda name, query, k=4, metadata_filter=None: by_collection[name])

    _, hits = multi_query_search([config.COLLECTION_JOBS_FULL, config.COLLECTION_LIVE], "Jobs?", k=2)

    # Top 2 JobSet hits, then the live hit: scores are not compared across collections
    assert [d.page_content for d, _ in hits] == ["JobSet 1", "JobSet 2", "Live ad"]


# --- 3. Hybrid search ---

# Ids a-f; for "kubernetes terraform" BM25 ranks c (both terms) before d (terraform only)
CORPUS = {
    "a": "python django web",
    "b": "java spring backend",
    "c": "kubernetes terraform cloud ops",
    "d": "terraform scripts",
    "e": "sales marketing",
    "f": "excel reporting",
}


class FakeChromaCollection:
    def __init__(self, n: int) -> None:
        self.n = n

    def count(self) -> int:
        return self.n


class FakeBM25Store:
    """What get_bm25_index reads from a Chroma store: _collection.count() and get()."""

    def __init__(self, labels: dict[str, str]) -> None:
        self._collection = FakeChromaCollection(len(CORPUS))
        self.labels = labels

    def get(self, include=None):
        ids = list(CORPUS)
        return {"ids": ids, "documents": [CORPUS[i] for i in ids], "metadatas": [{"esco_label": self.labels[i]} for i in ids]}


@pytest.fixture
def bm25_corpus(monkeypatch):
    labels = {"a": WEB, "b": SYSTEMS, "c": DB, "d": SYSTEMS, "e": WEB, "f": WEB}
    monkeypatch.setattr(hybrid, "_indexes", {})  # no index cached by another test
    monkeypatch.setattr(hybrid.retriever, "get_store", lambda name: FakeBM25Store(labels))
    return labels


def stored(doc_id: str, labels: dict[str, str]) -> Document:
    return doc(CORPUS[doc_id], doc_id, esco_label=labels[doc_id])


def test_bm25_search_ranks_by_keyword_score(bm25_corpus):
    hits = hybrid.bm25_search("job_postings_full", "kubernetes terraform")
    assert [d.id for d, _ in hits] == ["c", "d"]  # docs without the terms are dropped
    assert hits[0][1] > hits[1][1] > 0


def test_bm25_search_applies_the_metadata_filter(bm25_corpus):
    hits = hybrid.bm25_search("job_postings_full", "kubernetes terraform", metadata_filter={"esco_label": SYSTEMS})
    assert [d.id for d, _ in hits] == ["d"]


def test_hybrid_search_merges_vector_and_bm25_ordered_by_rrf_score(monkeypatch, bm25_corpus):
    # Vector ranking a, b, c; BM25 ranking c, d -> c is in both lists and wins
    vector = [(stored(i, bm25_corpus), dist) for i, dist in [("a", 0.2), ("b", 0.3), ("c", 0.4)]]
    calls = []
    monkeypatch.setattr(hybrid.retriever, "search",
                        lambda name, query, k, metadata_filter=None: calls.append((k, metadata_filter)) or vector)

    hits = hybrid.hybrid_search("job_postings_full", "kubernetes terraform", k=4)

    assert calls == [(hybrid.CANDIDATES, None)]  # vector side asks for the 20 candidates
    assert [d.id for d, _ in hits] == ["c", "a", "b", "d"]  # b and d tie (rank 2 once): vector list first
    scores = [score for _, score in hits]
    assert scores == pytest.approx([1 / 63 + 1 / 61, 1 / 61, 1 / 62, 1 / 62])
    assert scores == sorted(scores, reverse=True)  # bigger = better


def test_hybrid_search_returns_only_the_top_k(monkeypatch, bm25_corpus):
    vector = [(stored(i, bm25_corpus), 0.1) for i in ["a", "b", "c"]]
    monkeypatch.setattr(hybrid.retriever, "search", lambda name, query, k, metadata_filter=None: vector)
    assert [d.id for d, _ in hybrid.hybrid_search("job_postings_full", "kubernetes terraform", k=2)] == ["c", "a"]


# --- 4. Occupation vote ---

def test_majority_vote_picks_the_most_common_label():
    label, share, votes = occupation.majority_vote([WEB, SYSTEMS, WEB, DB, WEB, SYSTEMS])
    assert label == WEB
    assert share == pytest.approx(3 / 6)
    assert votes == Counter({WEB: 3, SYSTEMS: 2, DB: 1})


def test_majority_vote_tie_goes_to_the_best_ranked_hit():
    label, share, _ = occupation.majority_vote([SYSTEMS, WEB, WEB, SYSTEMS])
    assert label == SYSTEMS
    assert share == pytest.approx(0.5)


def test_occupation_requirements_use_the_majority_occupation(monkeypatch, tmp_path):
    # 4 web ads: javascript in all, html in 2 (50 %), php in 1 (25 %) -> required: javascript, html
    csv = tmp_path / "jobset_it.csv"
    pd.DataFrame([
        {"esco_label": WEB, "esco_id": 2513, "esco_skills": "javascript, html"},
        {"esco_label": WEB, "esco_id": 2513, "esco_skills": "javascript, html, php"},
        {"esco_label": WEB, "esco_id": 2513, "esco_skills": "javascript"},
        {"esco_label": WEB, "esco_id": 2513, "esco_skills": "javascript, javascript"},  # counted once per ad
        {"esco_label": SYSTEMS, "esco_id": 2511, "esco_skills": "analyse business requirements"},
    ]).to_csv(csv, index=False)
    monkeypatch.setattr(config, "JOBSET_CSV", csv)
    monkeypatch.setattr(config, "USE_HYBRID_FOR_ANALYSIS", False)
    monkeypatch.setattr(config, "REQUIRED_SKILL_SHARE", 0.3)
    # Top hits: the first one is a systems analyst ad, but web wins 3 of 5 votes
    hits = [(doc(f"Ad {i}", ad_id=i, esco_label=label, esco_id=eid), 0.1 * i)
            for i, (label, eid) in enumerate([(SYSTEMS, 2511), (WEB, 2513), (WEB, 2513), (DB, 2521), (WEB, 2513)])]
    calls = []
    monkeypatch.setattr(occupation.retriever, "search",
                        lambda name, query, k=4, metadata_filter=None: calls.append((name, query, k)) or hits)

    result = occupation.get_occupation_requirements("  Junior Web Developer ")

    assert calls == [(config.COLLECTION_JOBS_AGENT, "Junior Web Developer", 20)]
    assert result.occupation == WEB
    assert result.esco_id == 2513
    assert result.match_score == pytest.approx(3 / 5)
    assert result.votes == {SYSTEMS: 1, WEB: 3, DB: 1}
    assert result.ad_count == 4
    assert result.required == ["javascript", "html"]
    assert result.optional == ["php"]


def test_occupation_without_hits_is_an_input_error(monkeypatch):
    monkeypatch.setattr(config, "USE_HYBRID_FOR_ANALYSIS", False)
    monkeypatch.setattr(occupation.retriever, "search", lambda name, query, k=4, metadata_filter=None: [])
    with pytest.raises(ValueError, match="No occupation found"):
        occupation.get_occupation_requirements("Web developer")


# --- 5. ESCO mapping ---

class FakeEmbeddings:
    """One 2-d vector per skill; records the batches."""

    def __init__(self, vectors: dict[str, list[float]]) -> None:
        self.vectors = vectors
        self.batches: list[list[str]] = []

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        self.batches.append(list(texts))
        return [self.vectors[t] for t in texts]


class FakeSkillStore:
    """Nearest ESCO skill per vector (as Chroma returns it: document + distance)."""

    def __init__(self, nearest: dict[tuple, tuple[str, float]]) -> None:
        self.nearest = nearest

    def similarity_search_by_vector_with_relevance_scores(self, vector, k=1):
        if tuple(vector) not in self.nearest:
            return []
        skill, distance = self.nearest[tuple(vector)]
        return [(doc(skill, skill=skill), distance)]


@pytest.fixture
def esco(monkeypatch):
    monkeypatch.setattr(config, "ESCO_MATCH_MAX_DISTANCE", 0.8)
    embeddings = FakeEmbeddings({"SQL": [1.0, 0.0], "FastAPI": [0.0, 1.0], "Git": [0.5, 0.5]})
    store = FakeSkillStore({
        (1.0, 0.0): ("use query languages", 0.35),  # close: mapped
        (0.0, 1.0): ("Swift (computer programming)", 0.95),  # too far: keeps "FastAPI"
        (0.5, 0.5): ("Git", 0.8),  # exactly at the threshold: mapped
    })
    monkeypatch.setattr(esco_mapping.retriever, "get_embeddings", lambda: embeddings)
    monkeypatch.setattr(esco_mapping.retriever, "get_store", lambda name: store)
    return embeddings


def test_skill_within_the_threshold_is_mapped_and_one_above_keeps_its_name(esco):
    matches = esco_mapping.map_to_esco(["SQL", "FastAPI", "Git"]).matches

    assert [(m.cv_skill, m.esco_skill, m.matched) for m in matches] == [
        ("SQL", "use query languages", True),
        ("FastAPI", "FastAPI", False),
        ("Git", "Git", True),
    ]
    assert [m.distance for m in matches] == [0.35, 0.95, 0.8]
    assert esco.batches == [["SQL", "FastAPI", "Git"]]  # one embedding call for all skills
    assert esco_mapping.normalized_skills(esco_mapping.EscoMapping(matches=matches)) == [
        "use query languages", "FastAPI", "Git",
    ]


def test_map_to_esco_rejects_an_empty_list(esco):
    with pytest.raises(ValueError, match="must not be empty"):
        esco_mapping.map_to_esco([])
    assert esco.batches == []  # no embedding call


def test_map_to_esco_without_any_esco_skill_is_an_error(esco):
    esco.vectors["Rust"] = [9.0, 9.0]  # no nearest skill in the fake store
    with pytest.raises(ValueError, match="No ESCO skill found"):
        esco_mapping.map_to_esco(["Rust"])
