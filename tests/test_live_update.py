"""Tests for the Arbeitnow live update (HTTP mocked, in-memory Chroma, fake embeddings; no API calls)."""
import uuid

import chromadb
import httpx
import pytest

from nextrole import config
from nextrole.pipeline import live_update
from nextrole.pipeline.live_update import fetch_jobs, is_it_job, upsert_jobs
from nextrole.text_utils import strip_html


def job(slug: str, title: str, tags: list[str] | None = None, description: str = "<p>We build web apps.</p>") -> dict:
    """Job in the real Arbeitnow format (fields from the API)."""
    return {
        "slug": slug, "company_name": "ACME", "title": title, "description": description, "remote": True,
        "url": f"https://www.arbeitnow.com/jobs/companies/acme/{slug}", "tags": tags or [],
        "job_types": ["Full Time"], "location": "Berlin", "created_at": 1792751491,
    }


def page(jobs: list[dict], next_page: int | None) -> dict:
    next_url = f"{config.ARBEITNOW_URL}?page={next_page}" if next_page else None
    return {"data": jobs, "links": {"next": next_url}, "meta": {"per_page": 300}}


@pytest.fixture(autouse=True)
def no_retry_delay(monkeypatch):
    monkeypatch.setattr(live_update, "RETRY_DELAY_S", 0)


def mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# --- IT filter and HTML ---

@pytest.mark.parametrize("title, tags, expected", [
    ("Senior Softwareentwickler (m/w/d) C++", [], True),   # substring, German compound
    ("IT-System-Administrator:in 80-100%", [], True),     # "IT" as a whole word
    ("Backend Developer", [], True),
    ("Werkstudent Marketing", ["Data Science"], True),    # tag match
    ("Bilanzbuchhalter (m/w/d)", ["Finance"], False),
    ("Social Media Manager mit Erfahrung", [], False),    # "mit" / "Kitchen" must not match "IT"
    ("Kitchen staff", ["Gastronomie"], False),
])
def test_it_filter(title, tags, expected):
    assert is_it_job(job("x", title, tags)) is expected


def test_strip_html_keeps_text_and_lines():
    html = (
        "<h2>Hello &amp; welcome</h2><p>Line <b>one</b>\n  with   spaces</p>"
        "<ul><li>A</li><li>B</li></ul><script>alert(1)</script><style>p{}</style>"
    )
    assert strip_html(html) == "Hello & welcome\nLine one with spaces\nA\nB"
    assert strip_html(None) == ""


# --- Fetch ---

def test_fetch_follows_pages_up_to_max():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        n = int(request.url.params["page"])
        calls.append(n)
        return httpx.Response(200, json=page([job(f"j{n}", "Developer")], next_page=n + 1))

    errors: list[str] = []
    jobs = fetch_jobs(mock_client(handler), max_pages=2, errors=errors)
    assert [j["slug"] for j in jobs] == ["j1", "j2"]
    assert calls == [1, 2]
    assert errors == []


def test_fetch_stops_without_next_link():
    def handler(request):
        return httpx.Response(200, json=page([job("j1", "Developer")], next_page=None))

    assert len(fetch_jobs(mock_client(handler), max_pages=5, errors=[])) == 1


def test_fetch_retries_once_then_succeeds():
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectTimeout("timed out")
        return httpx.Response(200, json=page([job("j1", "Developer")], next_page=None))

    errors: list[str] = []
    assert len(fetch_jobs(mock_client(handler), max_pages=1, errors=errors)) == 1
    assert len(calls) == 2 and errors == []


def test_fetch_error_after_retry_is_recorded():
    def handler(request):
        return httpx.Response(503, text="down")

    errors: list[str] = []
    assert fetch_jobs(mock_client(handler), max_pages=2, errors=errors) == []
    assert len(errors) == 1 and "Page 1" in errors[0] and "503" in errors[0]


# --- Upsert ---

class FakeEmbed:
    """Deterministic 3-d vectors; counts embedded texts."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def __call__(self, texts: list[str]) -> list[list[float]]:
        self.texts += texts
        return [[1.0, 0.0, 0.0] if "Developer" in t else [0.0, 1.0, 0.0] for t in texts]


@pytest.fixture
def collections():
    client = chromadb.EphemeralClient()
    suffix = uuid.uuid4().hex[:8]  # the in-memory client is shared within the process
    live = client.create_collection(f"live_{suffix}")
    reference = client.create_collection(f"ref_{suffix}")
    reference.add(
        ids=["1", "2", "3"],
        embeddings=[[1.0, 0.0, 0.0], [0.9, 0.1, 0.0], [0.0, 1.0, 0.0]],
        documents=["web dev", "web dev 2", "data"],
        metadatas=[
            {"esco_label": "Web and multimedia developers", "esco_id": 2513, "ad_id": 1},
            {"esco_label": "Web and multimedia developers", "esco_id": 2513, "ad_id": 2},
            {"esco_label": "Systems analysts", "esco_id": 2511, "ad_id": 3},
        ],
    )
    return live, reference


def test_upsert_is_idempotent(collections, monkeypatch):
    monkeypatch.setattr(config, "LIVE_VOTE_K", 3)
    live, reference = collections
    embed = FakeEmbed()
    jobs = [job("a", "Backend Developer"), job("b", "Data Analyst"), job("a", "Backend Developer")]  # "a" twice

    new, updated, unchanged = upsert_jobs(jobs, live, reference, embed, first_seen=100)
    assert sorted(new) == ["a", "b"] and updated == [] and unchanged == []
    assert live.count() == 2
    meta = live.get(ids=["a"])["metadatas"][0]
    assert meta["source"] == "arbeitnow" and meta["url"].endswith("/a") and meta["company"] == "ACME"
    assert meta["esco_label"] == "Web and multimedia developers" and meta["esco_id"] == 2513
    assert meta["first_seen"] == 100 and meta["remote"] is True

    # Same fetch again: nothing new, nothing updated, nothing embedded
    embedded = len(embed.texts)
    assert upsert_jobs(jobs, live, reference, embed, first_seen=200) == ([], [], ["a", "b"])
    assert live.count() == 2 and len(embed.texts) == embedded


def test_changed_ad_is_updated_and_keeps_first_seen(collections, monkeypatch):
    monkeypatch.setattr(config, "LIVE_VOTE_K", 3)
    live, reference = collections
    upsert_jobs([job("a", "Backend Developer"), job("b", "Data Analyst")], live, reference, FakeEmbed(), 100)

    changed = job("a", "Backend Developer", description="<p>Now with Kubernetes.</p>")
    new, updated, unchanged = upsert_jobs([changed, job("b", "Data Analyst")], live, reference, FakeEmbed(), 200)
    assert (new, updated, unchanged) == ([], ["a"], ["b"])
    stored = live.get(ids=["a"], include=["documents", "metadatas"])
    assert "Kubernetes" in stored["documents"][0]
    assert stored["metadatas"][0]["first_seen"] == 100


# --- Whole run ---

def test_run_counts_and_never_raises(collections, monkeypatch):
    monkeypatch.setattr(config, "LIVE_VOTE_K", 3)
    live, reference = collections
    stores = {config.COLLECTION_LIVE: live, config.COLLECTION_JOBS_FULL: reference}
    monkeypatch.setattr(live_update, "get_store", lambda name: type("S", (), {"_collection": stores[name]})())
    monkeypatch.setattr(live_update, "get_embeddings", lambda: type("E", (), {"embed_documents": FakeEmbed()})())

    # Like the real API: page 2 repeats an ad of page 1
    pages = {
        1: page([job("a", "Backend Developer"), job("k", "Koch (m/w/d)")], next_page=2),
        2: page([job("a", "Backend Developer"), job("b", "Data Analyst")], next_page=3),
    }

    def handler(request):
        return httpx.Response(200, json=pages[int(request.url.params["page"])])

    progress: list[str] = []
    result = live_update.run(max_pages=2, client=mock_client(handler), on_progress=lambda f, t: progress.append(t))
    assert (result.fetched, result.duplicates, result.it_jobs, result.new, result.updated, result.unchanged) == (
        4, 1, 2, 2, 0, 0
    )
    assert sorted(result.new_ids) == ["a", "b"] and result.errors == []
    assert "Page 1: 2 jobs (per_page 300)" in progress and "Page 2: 2 jobs (per_page 300)" in progress

    # Second run: everything unchanged, and new + updated + unchanged == it_jobs
    result = live_update.run(max_pages=2, client=mock_client(handler))
    assert (result.new, result.updated, result.unchanged) == (0, 0, 2)
    assert result.new + result.updated + result.unchanged == result.it_jobs

    def failing(request):
        raise httpx.ConnectError("no network")

    result = live_update.run(max_pages=2, client=mock_client(failing))
    assert result.fetched == 0 and "ConnectError" in result.errors[0]


# --- Search with include_live ---

def test_job_search_include_live_adds_live_hits_with_source_and_url(monkeypatch):
    from langchain_core.documents import Document

    from nextrole.tools import job_search

    jobset = [(Document(page_content="Synthetic ad", metadata={"ad_id": 7, "esco_label": "Software developers"}), 0.6)]
    live = [(Document(page_content="Echte Anzeige", metadata={
        "source": "arbeitnow", "slug": "a", "title": "Backend Developer", "url": "https://www.arbeitnow.com/jobs/a",
        "esco_label": "Software developers"}), 0.9)]
    by_collection = {config.COLLECTION_JOBS_AGENT: jobset, config.COLLECTION_LIVE: live}
    monkeypatch.setattr(config, "USE_HYBRID_FOR_ANALYSIS", False)
    monkeypatch.setattr(job_search.retriever, "search", lambda name, query, k, metadata_filter=None: by_collection[name])

    without = job_search.search_job_postings("Developer", k=3)
    assert [(h.source, h.ad_id) for h in without.hits] == [("JobSet", 7)]

    # Live ads keep their own ranking (worse distance) and come after the JobSet hits
    hits = job_search.search_job_postings("Developer", k=3, include_live=True).hits
    assert [(h.source, h.ad_id, h.url) for h in hits] == [
        ("JobSet", 7, None), ("Arbeitnow", None, "https://www.arbeitnow.com/jobs/a"),
    ]
    assert hits[1].title == "Backend Developer"


def live_doc(slug: str, text: str, **metadata):
    from langchain_core.documents import Document

    return Document(page_content=text, metadata={
        "source": "arbeitnow", "slug": slug, "title": "Developer", "url": f"https://www.arbeitnow.com/jobs/{slug}",
        **metadata,
    })


@pytest.fixture
def live_search(monkeypatch):
    """search_job_postings with fake results: no JobSet hits, the given live hits (no embeddings)."""
    from nextrole.tools import job_search

    def run(live: list) -> list:
        by_collection = {config.COLLECTION_JOBS_AGENT: [], config.COLLECTION_LIVE: live}
        monkeypatch.setattr(config, "USE_HYBRID_FOR_ANALYSIS", False)
        monkeypatch.setattr(
            job_search.retriever, "search", lambda name, query, k, metadata_filter=None: by_collection[name]
        )
        return job_search.search_job_postings("Developer", include_live=True).hits
    return run


def test_live_hit_above_the_distance_threshold_is_dropped(live_search, monkeypatch):
    monkeypatch.setattr(config, "LIVE_MAX_DISTANCE", 1.0)
    hits = live_search([
        (live_doc("near", "Near", esco_label="Software developers"), 0.8),
        (live_doc("edge", "Edge", esco_label="Software developers"), 1.0),
        (live_doc("far", "Far", esco_label="Software developers"), 1.2),
    ])
    assert [h.url.rsplit("/", 1)[1] for h in hits] == ["near", "edge"]


def test_live_snippet_has_no_html(live_search):
    hits = live_search([(live_doc("a", "<p>Python &amp; SQL</p><ul><li>Remote</li></ul>",
                                  esco_label="Software developers"), 0.5)])
    assert hits[0].snippet == "Python & SQL\nRemote"


def test_live_hit_without_occupation_has_no_label(live_search):
    hits = live_search([(live_doc("a", "Ad"), 0.5), (live_doc("b", "Ad", esco_label="Software developers"), 0.5)])
    assert [h.esco_label for h in hits] == [None, "Software developers"]


def test_volatile_fields_and_promo_line_do_not_count_as_change(collections, monkeypatch):
    monkeypatch.setattr(config, "LIVE_VOTE_K", 3)
    live, reference = collections
    original = job("a", "Backend Developer", tags=["IT", "Remote"],
                   description="<p>We build web apps.</p><p>Find Jobs in Germany on Arbeitnow</p>")
    upsert_jobs([original], live, reference, FakeEmbed(), first_seen=100)
    assert live.get(ids=["a"])["metadatas"][0]["content_hash"] == live_update.content_hash(original)

    # Same content: other timestamp, tag order, URL parameters, rotating promo line, whitespace
    same = {
        **original,
        "created_at": 1792999999,
        "tags": ["Remote", "IT"],
        "url": original["url"] + "?utm_source=feed",
        "description": "<p>We build   web apps.</p><p>Find more English Speaking Jobs in Germany on Arbeitnow</p>",
    }
    embed = FakeEmbed()
    assert upsert_jobs([same], live, reference, embed, first_seen=200) == ([], [], ["a"])
    assert embed.texts == []  # not re-embedded

    # Real content change -> updated
    edited = {**original, "description": "<p>We build web apps with Go.</p>"}
    assert upsert_jobs([edited], live, reference, FakeEmbed(), first_seen=300) == ([], ["a"], [])
