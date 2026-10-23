"""Tool: find job ads that match a role (optionally within one occupation)."""
from pydantic import BaseModel

from nextrole import config
from nextrole.rag import retriever
from nextrole.rag.hybrid import hybrid_search

SNIPPET_CHARS = 300


class JobHit(BaseModel):
    """One job ad hit. score is the Chroma cosine distance (smaller = better) with vector search,
    or the RRF score (bigger = better) with hybrid search (config.USE_HYBRID_FOR_ANALYSIS)."""

    ad_id: int | None = None  # row index in the JobSet CSV; None for live ads
    esco_label: str
    score: float      # RRF score (bigger = better) with hybrid search, else Chroma distance (lower = better)
    snippet: str      # first SNIPPET_CHARS chars of the ad
    source: str = "JobSet"    # "JobSet" or "Arbeitnow"
    url: str | None = None    # live ads only
    title: str | None = None  # live ads only


def source_fields(metadata: dict) -> dict:
    """ad_id / source / url / title of a job ad document (JobSet or live Arbeitnow ad)."""
    if metadata.get("source") == "arbeitnow":
        return {"ad_id": None, "source": "Arbeitnow", "url": metadata.get("url"), "title": metadata.get("title")}
    return {"ad_id": int(metadata["ad_id"]), "source": "JobSet"}


def hit_key(metadata: dict) -> str | int:
    """One hit per ad: slug for live ads, ad_id for JobSet."""
    return metadata.get("slug") or int(metadata["ad_id"])


class JobSearchResult(BaseModel):
    """Structured result (Pydantic)."""

    query: str
    hits: list[JobHit]  # one hit per ad, best first


def search_job_postings(
    role: str,
    esco_label: str | None = None,
    k: int = 5,
    include_live: bool = False,
) -> JobSearchResult:
    """include_live: also return the top k live Arbeitnow ads (config.COLLECTION_LIVE) after the JobSet hits.

    Each collection keeps its own top k: scores are not comparable across them (short synthetic English
    JobSet ads vs. long real ads, often in German), so a merged ranking would bury the live ads.
    """
    if not role or not role.strip():
        raise ValueError("Role must not be empty.")

    metadata_filter = {"esco_label": esco_label} if esco_label else None
    search = hybrid_search if config.USE_HYBRID_FOR_ANALYSIS else retriever.search
    collections = [config.COLLECTION_JOBS_AGENT] + ([config.COLLECTION_LIVE] if include_live else [])

    hits: list[JobHit] = []
    for name in collections:
        # Sorted best first: the first hit per ad is its best (with full ads there is one per ad anyway)
        seen: set[str | int] = set()
        for doc, score in search(name, role.strip(), k, metadata_filter=metadata_filter):
            key = hit_key(doc.metadata)
            if key not in seen:
                seen.add(key)
                hits.append(JobHit(
                    esco_label=doc.metadata["esco_label"],
                    score=float(score),
                    snippet=doc.page_content[:SNIPPET_CHARS],
                    **source_fields(doc.metadata),
                ))
    return JobSearchResult(query=role, hits=hits)


def _print_hits(result: JobSearchResult) -> None:
    for h in result.hits:
        print(f"  [{h.ad_id or h.url}] {h.esco_label} ({h.score:.3f}): {h.snippet[:80]!r}")


if __name__ == "__main__":
    print("'Web developer', no filter:")
    _print_hits(search_job_postings("Web developer"))

    print("\n'Web developer', esco_label='Web and multimedia developers':")
    _print_hits(search_job_postings("Web developer", esco_label="Web and multimedia developers"))
