"""Tool: find job ads that match a role (optionally within one occupation)."""
from pydantic import BaseModel

from nextrole import config
from nextrole.rag import retriever
from nextrole.rag.hybrid import hybrid_search

SNIPPET_CHARS = 300


class JobHit(BaseModel):
    """One job ad hit. score is the Chroma cosine distance (smaller = better) with vector search,
    or the RRF score (bigger = better) with hybrid search (config.USE_HYBRID_FOR_ANALYSIS)."""

    ad_id: int        # row index in the JobSet CSV
    esco_label: str
    score: float      # RRF score (bigger = better) with hybrid search, else Chroma distance (lower = better)
    snippet: str      # first SNIPPET_CHARS chars of the ad


class JobSearchResult(BaseModel):
    """Structured result (Pydantic)."""

    query: str
    hits: list[JobHit]  # one hit per ad, best first


def search_job_postings(
    role: str,
    esco_label: str | None = None,
    k: int = 5,
) -> JobSearchResult:
    if not role or not role.strip():
        raise ValueError("Role must not be empty.")

    metadata_filter = {"esco_label": esco_label} if esco_label else None
    search = hybrid_search if config.USE_HYBRID_FOR_ANALYSIS else retriever.search
    results = search(config.COLLECTION_JOBS_AGENT, role.strip(), k, metadata_filter=metadata_filter)

    # Sorted best first: the first hit per ad is its best (with full ads there is one per ad anyway)
    hits: dict[int, JobHit] = {}
    for doc, score in results:
        ad_id = int(doc.metadata["ad_id"])
        if ad_id not in hits:
            hits[ad_id] = JobHit(
                ad_id=ad_id,
                esco_label=doc.metadata["esco_label"],
                score=float(score),
                snippet=doc.page_content[:SNIPPET_CHARS],
            )
    return JobSearchResult(query=role, hits=list(hits.values()))


def _print_hits(result: JobSearchResult) -> None:
    for h in result.hits:
        print(f"  [{h.ad_id}] {h.esco_label} ({h.score:.3f}): {h.snippet[:80]!r}")


if __name__ == "__main__":
    print("'Web developer', no filter:")
    _print_hits(search_job_postings("Web developer"))

    print("\n'Web developer', esco_label='Web and multimedia developers':")
    _print_hits(search_job_postings("Web developer", esco_label="Web and multimedia developers"))
