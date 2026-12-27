"""Tests for GET /analytics (events and evaluation file in tmp_path, no API calls)."""
import json

import pytest
from fastapi.testclient import TestClient

from nextrole import analytics, config
from nextrole.api import auth
from nextrole.api.main import app

MODEL = config.LLM_MODEL


@pytest.fixture(autouse=True)
def files(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client uses http
    auth._attempts.clear()
    rag = tmp_path / "rag.md"
    rag.write_text("## Results\n\n| strategy | hit_rate | avg latency |\n|---|---|---|\n| A | 0.5 | 2 s |\n")
    monkeypatch.setattr(analytics, "RAG_EVALUATION_FILE", rag)


def login() -> TestClient:
    client = TestClient(app)
    response = client.post("/auth/register", json={"username": "alice", "password": "correct horse 42"})
    assert response.status_code == 200
    return client


def write(path, *events):
    path.write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")


def llm_call(day: str) -> dict:
    return {"type": "llm_call", "timestamp": f"{day}T12:00:00+00:00", "model": MODEL, "cost": 0.5,
            "duration_s": 2.0, "step": "chat", "request_id": day}


def test_login_required():
    assert TestClient(app).get("/analytics").status_code == 401


def test_no_events():
    body = login().get("/analytics").json()
    assert body["report"] is None and body["first"] is None
    assert body["rag"] == [{"strategy": "A", "hit_rate": 0.5, "avg latency (s)": 2}]


def test_report_and_filters(events_file):
    write(events_file, llm_call("2026-01-01"), llm_call("2026-01-03"))
    client = login()
    body = client.get("/analytics").json()
    assert (body["models"], body["first"], body["last"]) == ([MODEL], "2026-01-01", "2026-01-03")
    assert body["report"]["kpis"]["requests"] == 2
    assert body["report"]["cost_per_day"][0] == {"date": "2026-01-01", "model": MODEL, "calls": 1, "cost": 0.5}

    body = client.get("/analytics", params={"start": "2026-01-02"}).json()
    assert body["report"]["kpis"]["total_cost"] == 0.5
    assert client.get("/analytics", params={"model": ""}).json()["report"] is None
    assert client.get("/analytics", params={"end": "2025-01-01"}).json()["report"] is None


def test_live_runs(events_file):
    write(events_file, {"type": "live_update", "timestamp": "2026-01-01T12:00:00+00:00",
                        "new": 3, "updated": 1, "unchanged": 0, "errors": 0})
    (run,) = login().get("/analytics").json()["report"]["live_runs"]
    assert (run["new"], run["updated"]) == (3, 1) and run["run"].startswith("2026-01-01")
