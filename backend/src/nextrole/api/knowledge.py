"""Knowledge base: what is in Chroma, and a search that shows the RAG steps.

Reading is open to guests: local reads only, so it needs no OpenRouter key.
The search calls the LLM and embeddings, so it needs a login, a key (the server's or the user's)
and uses the per-user limits.
"""
from typing import Annotated

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nextrole import config, user_limits
from nextrole.api.limits import Ai, CurrentUser, limit_user
from nextrole.guard import check_model_flag, check_user_input, is_injection
from nextrole.monitoring import log_event
from nextrole.rag import retriever
from nextrole.rag.query_translation import multi_query_search
from nextrole.resilience import hide_error_messages
from nextrole.text_utils import shorten_preview

# The collections shown on the knowledge base page
COLLECTIONS = [
    config.COLLECTION_JOBS,
    config.COLLECTION_JOBS_FULL,
    config.COLLECTION_SKILLS,
    config.COLLECTION_OCCUPATIONS,
    config.COLLECTION_LIVE,
]
JOB_COLLECTIONS = [config.COLLECTION_JOBS, config.COLLECTION_JOBS_FULL, config.COLLECTION_LIVE]
AB_COLLECTIONS = {"A: full ads": config.COLLECTION_JOBS_FULL, "B: chunks 1000/200": config.COLLECTION_JOBS}
SNIPPET_CHARS = 300


router = APIRouter(prefix="/knowledge", tags=["knowledge base"])


class Occupation(BaseModel):
    occupation: str
    ads: int


class Overview(BaseModel):
    counts: dict[str, int]  # collection -> documents, in display order
    occupations: list[Occupation]  # most ads first
    job_collections: list[str]  # these can be filtered by occupation
    hybrid_default: bool


class SearchRequest(BaseModel):
    question: str
    collection: str = config.COLLECTION_JOBS  # ignored if compare
    compare: bool = False  # chunking A/B
    hybrid: bool = config.USE_HYBRID_FOR_KNOWLEDGE
    occupation: str | None = None  # job ad collections only
    k: Annotated[int, Field(ge=3, le=10)] = 4


class Hit(BaseModel):
    label: str
    url: str | None  # live ads only
    score: float
    preview: str
    full_text: str | None  # set if the preview is shortened


class SearchColumn(BaseModel):
    name: str  # collection, or the A/B side
    language: str
    language_name: str
    english_query: str
    variants: list[str]
    hits: list[Hit]


class SearchResponse(BaseModel):
    question: str
    hybrid: bool  # True: score = RRF (bigger = better), else distance (smaller = better)
    columns: list[SearchColumn]


@router.get("")
def overview() -> Overview:
    """Local reads only, no API call."""
    counts = {name: retriever.get_store(name)._collection.count() for name in COLLECTIONS}
    data = retriever.get_store(config.COLLECTION_OCCUPATIONS).get(include=["metadatas"])
    occupations = [Occupation(occupation=m["esco_label"], ads=m["ad_count"]) for m in data["metadatas"]]
    return Overview(
        counts=counts,
        occupations=sorted(occupations, key=lambda o: o.ads, reverse=True),
        job_collections=JOB_COLLECTIONS,
        hybrid_default=config.USE_HYBRID_FOR_KNOWLEDGE,
    )


def _hit(doc, score: float) -> Hit:
    metadata = doc.metadata
    url = None
    if metadata.get("source") == "arbeitnow":
        label = f"Arbeitnow · {metadata['title']} · {metadata['esco_label']}"
        url = metadata["url"]
    else:
        label = metadata.get("esco_label") or metadata.get("skill", "-")
        if "ad_id" in metadata:
            label = f"JobSet · Ad {metadata['ad_id']} · {label}"
    preview, shortened = shorten_preview(doc.page_content, SNIPPET_CHARS)
    return Hit(
        label=label, url=url, score=score, preview=preview, full_text=doc.page_content if shortened else None
    )


def _check(body: SearchRequest) -> None:
    """Input checks, before the limits and any paid call."""
    if body.collection not in COLLECTIONS:
        raise HTTPException(400, "Unknown collection.")
    guard = check_user_input(body.question)
    if not guard.ok:
        raise HTTPException(400, guard.reason)


def _search(body: SearchRequest, tracker: user_limits.UserUsageTracker) -> SearchResponse:
    hide_error_messages()  # log lines must not quote the question
    targets = AB_COLLECTIONS if body.compare else {body.collection: body.collection}
    filterable = body.compare or body.collection in JOB_COLLECTIONS
    metadata_filter = {"esco_label": body.occupation} if body.occupation and filterable else None
    columns = []
    try:
        # Each A/B side runs its own search (incl. query translation)
        for name, collection in targets.items():
            plan, hits = multi_query_search(
                collection, body.question, body.k, metadata_filter,
                run_config={"callbacks": [tracker]}, hybrid=body.hybrid,
            )
            # The translation call also judges the question; the patterns check its English translation
            verdict = check_model_flag(bool(plan.injection_attempt) or is_injection(plan.english_query))
            if not verdict.ok:
                raise HTTPException(400, verdict.reason)
            columns.append(SearchColumn(
                name=name,
                language=plan.language,
                language_name=config.SUPPORTED_LANGUAGES[plan.language],
                english_query=plan.english_query,
                variants=plan.variants,
                hits=[_hit(doc, score) for doc, score in hits],
            ))
    except (RuntimeError, ValueError) as e:
        log_event("error", step="knowledge", error=type(e).__name__)
        raise HTTPException(502, "Sorry, the search failed. Please try again.") from None
    return SearchResponse(question=body.question, hybrid=body.hybrid, columns=columns)


@router.post("/search")
async def search(body: SearchRequest, user: CurrentUser, ai: Ai) -> SearchResponse:
    await run_in_threadpool(_check, body)
    tracker = await limit_user(user, ai)  # rejected input does not count for the limits
    return await run_in_threadpool(_search, body, tracker)
