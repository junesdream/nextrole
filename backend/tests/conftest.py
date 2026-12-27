"""Shared fixtures."""
import json

import pytest

from nextrole import config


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
