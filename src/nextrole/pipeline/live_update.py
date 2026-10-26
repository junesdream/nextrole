"""Fetch live IT job ads from Arbeitnow into the live_postings collection.

Run: uv run python -m nextrole.pipeline.live_update

JobSet stays the main knowledge base; live ads only go into config.COLLECTION_LIVE.
API: https://www.arbeitnow.com/api/job-board-api (free, no key, 300 ads per page).
Job fields used: slug, title, company_name, location, remote, url, tags, description (HTML), created_at (unix).
"""
import hashlib
import logging
import re
import time
from collections.abc import Callable
from datetime import datetime
from html.parser import HTMLParser
from typing import ClassVar

import httpx
from pydantic import BaseModel

from nextrole import config
from nextrole.monitoring import log_event, setup_logging
from nextrole.rag.retriever import get_embeddings, get_store
from nextrole.tools.occupation import majority_vote

logger = logging.getLogger("nextrole")

SOURCE = "arbeitnow"
RETRY_DELAY_S = 2  # wait before the one retry of a failed request
USER_AGENT = "NextRole/0.1 (learning project; https://www.arbeitnow.com attribution)"

Progress = Callable[[float, str], None]  # (fraction 0-1, text)

# Arbeitnow adds a promo line that rotates between responses ("Find Jobs in Germany on Arbeitnow",
# "Find more English Speaking Jobs in France on Arbeitnow", ...), also inline in place of e-mail addresses
_PROMO = re.compile(r"Find (?:more English Speaking )?Jobs in [\w .'-]+? on Arbeitnow", re.IGNORECASE)
_URL_PARAMS = re.compile(r"(https?://[^\s?#]+)[?#]\S*")  # tracking parameters in URLs


class RunResult(BaseModel):
    started: str   # ISO time with offset
    finished: str
    fetched: int = 0     # rows loaded from the API (all pages, incl. duplicates)
    duplicates: int = 0  # rows whose slug was already on an earlier page (pages overlap)
    it_jobs: int = 0     # unique ads that passed the IT filter; = new + updated + unchanged
    new: int = 0         # slugs not in live_postings before
    updated: int = 0     # slugs already there with changed text
    unchanged: int = 0   # slugs already there with the same text (not re-embedded)
    errors: list[str] = []
    new_ids: list[str] = []  # slugs of the new ads (for the digest)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# --- Fetch ---

def _get_json(client: httpx.Client, url: str, params: dict) -> dict:
    """GET with one retry on timeouts, HTTP errors and invalid JSON."""
    for attempt in (1, 2):
        try:
            response = client.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as e:
            if attempt == 2:
                raise
            logger.warning("retry %s %s after %s: %s", url, params, type(e).__name__, e, extra={"step": "live_update"})
            time.sleep(RETRY_DELAY_S)
    raise AssertionError("unreachable")


def fetch_jobs(
    client: httpx.Client, max_pages: int, errors: list[str], on_progress: Progress | None = None
) -> list[dict]:
    """Jobs of up to max_pages pages; a page that fails twice is recorded in errors and stops paging."""
    jobs: list[dict] = []
    for page in range(1, max_pages + 1):
        if on_progress:
            on_progress(0.4 * (page - 1) / max_pages, f"Fetching page {page} of {max_pages}...")
        try:
            data = _get_json(client, config.ARBEITNOW_URL, {"page": page})
        except (httpx.HTTPError, ValueError) as e:
            errors.append(f"Page {page}: {type(e).__name__}: {e}")
            break
        page_jobs = data.get("data") or []
        jobs.extend(page_jobs)
        per_page = (data.get("meta") or {}).get("per_page", "?")
        if on_progress:
            on_progress(0.4 * page / max_pages, f"Page {page}: {len(page_jobs)} jobs (per_page {per_page})")
        if not (data.get("links") or {}).get("next"):
            break
    return jobs


# --- Filter and clean ---

def _keyword_patterns(keywords: list[str]) -> list[re.Pattern]:
    # "IT" only as a whole word and case-sensitive, else every "it" would match
    return [
        re.compile(rf"\b{re.escape(kw)}\b") if kw.isupper() else re.compile(re.escape(kw), re.IGNORECASE)
        for kw in keywords
    ]


_IT_PATTERNS = _keyword_patterns(config.LIVE_IT_KEYWORDS)


def is_it_job(job: dict) -> bool:
    """True if the title or a tag contains an IT keyword."""
    texts = [job.get("title") or "", *(job.get("tags") or [])]
    return any(p.search(text) for p in _IT_PATTERNS for text in texts)


class _TextExtractor(HTMLParser):
    BLOCK_TAGS: ClassVar[frozenset[str]] = frozenset(
        {"p", "br", "li", "ul", "ol", "div", "tr", "h1", "h2", "h3", "h4", "h5", "h6"}
    )
    SKIP_TAGS: ClassVar[frozenset[str]] = frozenset({"script", "style"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)  # &amp; -> &
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in self.SKIP_TAGS:
            self._skip += 1
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP_TAGS:
            self._skip = max(0, self._skip - 1)
        elif tag in self.BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            # Newlines in HTML source are just spaces; only block tags start a new line
            self.parts.append(re.sub(r"\s+", " ", data))


def strip_html(html: str | None) -> str:
    """Plain text: tags removed, entities decoded, one line per block, no empty lines."""
    parser = _TextExtractor()
    parser.feed(html or "")
    parser.close()
    lines = (re.sub(r"\s+", " ", line).strip() for line in "".join(parser.parts).splitlines())
    return "\n".join(line for line in lines if line)


def job_text(job: dict) -> str:
    """Document text: title, company / location, then the plain description."""
    where = " · ".join(x for x in [job.get("company_name"), job.get("location"),
                                   "remote" if job.get("remote") else None] if x)
    return f"{job.get('title', '')}\n{where}\n\n{strip_html(job.get('description'))}".strip()


def _normalize(text: str | None) -> str:
    text = _URL_PARAMS.sub(r"\1", text or "")
    return re.sub(r"\s+", " ", text).strip().casefold()


def content_hash(job: dict) -> str:
    """Hash over normalized title, company, location and description (promo line removed).

    Volatile fields (created_at, tags and their order, url, remote, job_types) do not count.
    """
    description = _PROMO.sub(" ", strip_html(job.get("description")))
    parts = [job.get("title"), job.get("company_name"), job.get("location"), description]
    return hashlib.sha256("\x1f".join(_normalize(p) for p in parts).encode("utf-8")).hexdigest()


def job_metadata(job: dict) -> dict:
    """Chroma metadata (str/int/float/bool only, no None)."""
    return {
        "source": SOURCE,
        "slug": job["slug"],
        "title": job.get("title") or "",
        "url": job.get("url") or "",
        "company": job.get("company_name") or "",
        "location": job.get("location") or "",
        "created_at": int(job.get("created_at") or 0),
        "remote": bool(job.get("remote")),
        "tags": ", ".join(job.get("tags") or []),
        "content_hash": content_hash(job),
    }


# --- Store ---

def upsert_jobs(
    jobs: list[dict],
    live,       # chromadb Collection for live ads
    reference,  # chromadb Collection with JobSet full ads (esco_label vote)
    embed: Callable[[list[str]], list[list[float]]],
    first_seen: int,
) -> tuple[list[str], list[str], list[str]]:
    """Upsert jobs with id = slug. Unchanged ads are skipped (no embedding cost).

    Returns (new, updated, unchanged) slugs; together they are the unique slugs of jobs.
    """
    by_slug = {job["slug"]: job for job in jobs if job.get("slug")}  # duplicates within a fetch
    if not by_slug:
        return [], [], []
    existing = live.get(ids=list(by_slug), include=["documents", "metadatas"])
    old = {i: (doc, meta) for i, doc, meta in zip(existing["ids"], existing["documents"], existing["metadatas"])}

    texts = {slug: job_text(job) for slug, job in by_slug.items()}
    # Changed = content hash differs (ads stored before the hash existed count as changed once)
    hashes = {slug: content_hash(job) for slug, job in by_slug.items()}
    changed = [slug for slug in by_slug if slug not in old or old[slug][1].get("content_hash") != hashes[slug]]
    unchanged = [slug for slug in by_slug if slug not in changed]
    if not changed:
        return [], [], unchanged
    if reference.count() == 0:
        raise RuntimeError(f"'{config.COLLECTION_JOBS_FULL}' is empty. Build it with `uv run python -m nextrole.pipeline.ingest`.")

    # One embedding per ad, used for the vote and for the stored vector
    vectors = embed([texts[slug][: config.LIVE_EMBED_CHARS] for slug in changed])
    neighbours = reference.query(
        query_embeddings=vectors, n_results=min(config.LIVE_VOTE_K, reference.count()), include=["metadatas"]
    )["metadatas"]

    metadatas = []
    for slug, hits in zip(changed, neighbours):
        label, share, _ = majority_vote([m["esco_label"] for m in hits])
        esco_id = next(int(m["esco_id"]) for m in hits if m["esco_label"] == label)
        meta = {**job_metadata(by_slug[slug]), "esco_label": label, "esco_id": esco_id, "vote_share": share}
        # Keep the first time we saw the ad (digest = ads first seen since the last run)
        meta["first_seen"] = old[slug][1].get("first_seen", first_seen) if slug in old else first_seen
        metadatas.append(meta)

    live.upsert(ids=changed, embeddings=vectors, documents=[texts[s] for s in changed], metadatas=metadatas)
    new = [s for s in changed if s not in old]
    return new, [s for s in changed if s in old], unchanged


def run(
    max_pages: int = config.LIVE_MAX_PAGES,
    client: httpx.Client | None = None,
    on_progress: Progress | None = None,
) -> RunResult:
    """Fetch, filter and upsert live ads. Errors are recorded in the result, not raised."""
    result = RunResult(started=now_iso(), finished="")
    start = time.perf_counter()
    # Same second as "started", so the digest filter (first_seen > previous start) is exact
    first_seen = int(datetime.fromisoformat(result.started).timestamp())
    try:
        http = client or httpx.Client(timeout=config.LIVE_TIMEOUT_S, headers={"User-Agent": USER_AGENT})
        with http:
            jobs = fetch_jobs(http, max_pages, result.errors, on_progress)
        result.fetched = len(jobs)
        # Arbeitnow pages overlap (page 2 repeats ads of page 1): one ad per slug
        unique = list({job["slug"]: job for job in jobs if job.get("slug")}.values())
        result.duplicates = len(jobs) - len(unique)
        it_jobs = [job for job in unique if is_it_job(job)]
        result.it_jobs = len(it_jobs)

        if it_jobs:
            if on_progress:
                on_progress(0.5, f"Saving {len(it_jobs)} IT ads (only new or changed ads are embedded)...")
            embeddings = get_embeddings()
            new, updated, unchanged = upsert_jobs(
                it_jobs,
                get_store(config.COLLECTION_LIVE)._collection,
                get_store(config.COLLECTION_JOBS_FULL)._collection,
                embeddings.embed_documents,
                first_seen,
            )
            result.new, result.updated, result.unchanged, result.new_ids = len(new), len(updated), len(unchanged), new
    except Exception as e:  # noqa: BLE001 - embedding API, Chroma, unexpected API format: recorded, not raised
        result.errors.append(f"{type(e).__name__}: {e}")
    result.finished = now_iso()
    if on_progress:
        on_progress(1.0, "Done")

    logger.log(
        logging.WARNING if result.errors else logging.INFO,
        "fetched=%d duplicates=%d it_jobs=%d new=%d updated=%d unchanged=%d errors=%s",
        result.fetched, result.duplicates, result.it_jobs, result.new, result.updated, result.unchanged,
        result.errors or "-",
        extra={"step": "live_update"},
    )
    log_event(
        "live_update", step="live_update", model=None,  # no chat model; embeddings only
        duration_s=round(time.perf_counter() - start, 3),
        fetched=result.fetched, it_jobs=result.it_jobs, new=result.new, updated=result.updated,
        unchanged=result.unchanged, errors=len(result.errors),
    )
    return result


if __name__ == "__main__":
    setup_logging()
    r = run(on_progress=lambda fraction, text: print(f"[{fraction:.0%}] {text}"))
    print(r.model_dump_json(indent=2, exclude={"new_ids"}))
