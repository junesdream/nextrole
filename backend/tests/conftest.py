"""Shared fixtures."""
import json

import pytest

from nextrole import config
from nextrole.rag import embedding_cache
from nextrole.tools import skill_evidence


@pytest.fixture(autouse=True)
def no_job_ads(monkeypatch):
    """The evidence search reads no CSV and no vector DB; tests of it set their own ads."""
    monkeypatch.setattr(skill_evidence, "role_ads", lambda occupation: {})
    monkeypatch.setattr(skill_evidence, "semantic_candidates", lambda skills, occupation, ads: {})


@pytest.fixture(autouse=True)
def skill_embeddings(tmp_path, monkeypatch):
    """No embedding calls for skill matching: every name gets its own direction, so only equal names match."""
    monkeypatch.setattr(config, "EMBEDDING_CACHE_DB", tmp_path / "embedding_cache.db")
    axes: dict[str, int] = {}

    def vector(text):
        axis = axes.setdefault(text.lower(), len(axes))
        return [float(i == axis) for i in range(512)]

    monkeypatch.setattr(embedding_cache, "_request_embeddings", lambda texts: [vector(t) for t in texts])


@pytest.fixture(autouse=True)
def events_file(tmp_path, monkeypatch):
    """Events of every test go to a temp file, never into logs/events.jsonl."""
    path = tmp_path / "events.jsonl"
    monkeypatch.setattr(config, "EVENTS_FILE", path)
    return path


@pytest.fixture(autouse=True)
def fake_api_key(monkeypatch):
    """Tests never call the API and do not depend on a .env; tests of the missing key set None."""
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", "test-key")


@pytest.fixture
def post_live():
    """POST with live progress: returns (response, [(event, data), ...]); no events if it was rejected."""
    def post(client, path, headers=None, **kwargs):
        response = client.post(path, headers={"Accept": "text/event-stream", **(headers or {})}, **kwargs)
        events = []
        if response.headers["content-type"].startswith("text/event-stream"):
            for block in response.text.split("\n\n"):
                if block:
                    event, data = block.split("\n", 1)
                    events.append((event.removeprefix("event: "), json.loads(data.removeprefix("data: "))))
        return response, events

    return post
