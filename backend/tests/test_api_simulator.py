"""Tests for the failure simulator of the API (SQLite in tmp_path, fake model, no API calls)."""
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from nextrole import agent, config, profiles, users
from nextrole.api import auth
from nextrole.api.main import app
from nextrole.evaluation.failure_check import FakeChatModel
from nextrole.tools.esco_mapping import EscoMapping

PASSWORD = "correct horse 42"
RATE_LIMITED = {"X-NextRole-Failure": "llm_rate_limit"}
NO_ESCO = {"X-NextRole-Failure": "tool_unavailable", "X-NextRole-Failure-Tool": "map_to_esco"}


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client uses http
    monkeypatch.setattr(config, "DEV_MODE", True)
    monkeypatch.setattr(config, "LLM_RETRY_BACKOFF_S", 0)
    auth._attempts.clear()
    model = FakeChatModel(messages=iter([AIMessage(content="Hello.") for _ in range(3)]))
    monkeypatch.setattr(agent, "get_llm", lambda model_id=None: model)


def login() -> TestClient:
    client = TestClient(app)
    response = client.post("/auth/register", json={"username": "alice", "password": PASSWORD})
    assert response.status_code == 200
    profiles.save_profile(users.login("alice", PASSWORD).id, "Web developer", "my CV", ["Python"], True, False)
    return client


def chat(client, headers) -> dict:
    return client.post("/chat", json={"message": "hi"}, headers=headers).json()["messages"][-1]


def test_options_only_in_dev_mode(monkeypatch):
    body = TestClient(app).get("/simulator").json()
    assert "llm_rate_limit" in body["kinds"] and "map_to_esco" in body["tools"]
    monkeypatch.setattr(config, "DEV_MODE", False)
    assert TestClient(app).get("/simulator").status_code == 404


def test_simulated_rate_limit_reaches_the_model_call(post_live):
    client = login()
    assert chat(client, RATE_LIMITED)["fallback_models"] == ["Anthropic Claude Haiku 5.5"]
    assert chat(client, {})["fallback_models"] == []  # only the request with the header
    _, events = post_live(client, "/chat", json={"message": "hi"}, headers=RATE_LIMITED)
    assert events[-1][1]["messages"][-1]["fallback_models"]  # also in the thread of the stream


def test_simulated_tool_failure():
    response = login().post("/skill-gap", json={}, headers=NO_ESCO)
    assert response.status_code == 502 and "map_to_esco" in response.json()["detail"]


def test_retry_without_the_header_runs_the_tool(monkeypatch):
    def map_call(i: int) -> AIMessage:
        return AIMessage(content="", tool_calls=[{"name": "map_to_esco", "args": {"skills": ["Python"]}, "id": f"c{i}"}])

    model = FakeChatModel(messages=iter([
        map_call(1), AIMessage(content="First answer."), map_call(2), AIMessage(content="Second answer."),
    ]))
    monkeypatch.setattr(agent, "get_llm", lambda model_id=None: model)
    calls = []
    monkeypatch.setattr(agent, "_map_to_esco", lambda skills: calls.append(skills) or EscoMapping(matches=[]))
    client = login()

    first = chat(client, NO_ESCO)
    assert first["tool_calls"][0]["result"]["status"] == "error"
    assert calls == []  # the simulated failure stopped the tool

    # Simulator switched off: the FIRST retry must already run the tool
    second = chat(client, {})
    assert second["content"] == "Second answer."
    assert calls == [["Python"]]
    assert all(c["result"].get("status") != "error" for c in second["tool_calls"])


def test_headers_are_ignored_without_dev_mode(monkeypatch):
    monkeypatch.setattr(config, "DEV_MODE", False)
    client = login()
    assert chat(client, RATE_LIMITED)["fallback_models"] == []
    # Not even checked
    assert client.get("/health", headers={"X-NextRole-Failure": "nonsense"}).status_code == 200


@pytest.mark.parametrize("headers", [
    {"X-NextRole-Failure": "nonsense"},
    {"X-NextRole-Failure": "timeout"},
    {"X-NextRole-Failure": "timeout", "X-NextRole-Failure-Tool": "rm"},
])
def test_unknown_values_are_rejected(headers):
    assert TestClient(app).get("/health", headers=headers).status_code == 400
