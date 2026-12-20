"""Shared fixtures."""
import pytest

from nextrole import config


@pytest.fixture(autouse=True)
def events_file(tmp_path, monkeypatch):
    """Events of every test go to a temp file, never into logs/events.jsonl."""
    path = tmp_path / "events.jsonl"
    monkeypatch.setattr(config, "EVENTS_FILE", path)
    return path
