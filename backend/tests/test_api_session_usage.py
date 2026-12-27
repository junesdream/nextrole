"""Tests for GET /usage/session (SQLite in tmp_path, fake model, no API calls)."""
import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

from nextrole import agent, config, profiles, sessions, users
from nextrole.api import auth
from nextrole.api.main import app
from nextrole.evaluation.failure_check import FakeChatModel

PASSWORD = "correct horse 42"
EMPTY = {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0}


@pytest.fixture(autouse=True)
def fakes(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client uses http
    auth._attempts.clear()
    usage = {"input_tokens": 200, "output_tokens": 1000, "total_tokens": 1200}
    model = FakeChatModel(messages=iter([AIMessage(content="ok", usage_metadata=usage) for _ in range(3)]))
    monkeypatch.setattr(agent, "get_llm", lambda model_id=None: model)


def login(path="/auth/register", username="alice") -> TestClient:
    client = TestClient(app)
    response = client.post(path, json={"username": username, "password": PASSWORD})
    assert response.status_code == 200
    user = users.login(username, PASSWORD)
    profiles.save_profile(user.id, "Web developer", "my CV", ["Python"], True, False)
    return client


def ask(client) -> None:
    assert client.post("/chat", json={"message": "hi"}).status_code == 200


def session_usage(client) -> dict:
    return client.get("/usage/session").json()


def test_login_required():
    assert TestClient(app).get("/usage/session").status_code == 401


def test_calls_and_tokens_are_added_up():
    client = login()
    assert session_usage(client) == EMPTY
    ask(client)
    ask(client)
    body = session_usage(client)
    assert (body["calls"], body["input_tokens"], body["output_tokens"]) == (2, 400, 2000)
    assert body["cost_usd"] == pytest.approx(client.get("/usage").json()["cost_usd"])


def test_each_login_has_its_own_totals():
    first = login()
    ask(first)
    second = login("/auth/login")
    assert session_usage(second) == EMPTY
    assert session_usage(first)["calls"] == 1
    assert session_usage(login(username="bob")) == EMPTY


def test_logout_removes_the_totals_but_not_the_daily_cost():
    client = login()
    ask(client)
    session_id = sessions.get_user(client.cookies[config.SESSION_COOKIE]).session_id
    client.post("/auth/logout")
    assert sessions.usage(session_id)["calls"] == 0
    sessions.add_usage(session_id, 1, 1, 1, 1.0)  # a request that finishes after the logout
    assert sessions.usage(session_id)["calls"] == 0
    assert login("/auth/login").get("/usage").json()["cost_usd"] > 0
