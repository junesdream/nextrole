"""Tests for the per-user limits (SQLite in tmp_path, fake LLM, no API calls)."""
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from nextrole import config, user_limits, users
from nextrole.api import auth, limits
from nextrole.monitoring import user_hash

PASSWORD = "correct horse 42"
NOON = 1_800_000_000 // 86400 * 86400 + 12 * 3600  # 12:00 UTC


def fake_llm_call(tracker: user_limits.UserUsageTracker, output_tokens: int) -> None:
    usage = {"input_tokens": 0, "output_tokens": output_tokens, "total_tokens": output_tokens}
    llm = GenericFakeChatModel(messages=iter([AIMessage(content="ok", usage_metadata=usage)]))
    llm.invoke("hi", config={"callbacks": [tracker]})


# Test app with stand-ins for the later LLM endpoints
app = FastAPI()
app.include_router(auth.router)
app.include_router(limits.router)
Tracker = Annotated[user_limits.UserUsageTracker, Depends(limits.limit_user)]


@app.post("/ask")
def ask(tracker: Tracker) -> dict:
    fake_llm_call(tracker, output_tokens=1000)
    return {"ok": True}


@app.post("/fail")
def fail(tracker: Tracker) -> None:
    fake_llm_call(tracker, output_tokens=1000)
    raise RuntimeError("a later step failed")


@pytest.fixture(autouse=True)
def clock(tmp_path, monkeypatch):
    """Temporary database and events file, and a time the test can move."""
    now = [NOON]
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "EVENTS_FILE", tmp_path / "events.jsonl")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client uses http
    monkeypatch.setattr(user_limits, "_now", lambda: now[0])
    auth._attempts.clear()
    return now


def login(username: str = "alice") -> TestClient:
    """A new client (like a new browser) with a logged-in user."""
    client = TestClient(app, raise_server_exceptions=False)
    credentials = {"username": username, "password": PASSWORD}
    if client.post("/auth/login", json=credentials).status_code != 200:
        assert client.post("/auth/register", json=credentials).status_code == 200
    return client


def use_up_rate_limit(client: TestClient) -> None:
    for _ in range(config.RATE_LIMIT_PER_MINUTE):
        assert client.post("/ask").status_code == 200


def use_up_budget(username: str = "alice") -> None:
    user = users.login(username, PASSWORD)
    user_limits.add_usage(user.id, config.USER_DAILY_BUDGET_USD, 0, 0)


def test_login_required():
    client = TestClient(app)
    assert client.post("/ask").status_code == 401
    assert client.get("/usage").status_code == 401


def test_rate_limit(clock):
    client = login()
    use_up_rate_limit(client)
    response = client.post("/ask")
    assert response.status_code == 429
    assert "Too many requests" in response.json()["detail"]
    assert response.headers["retry-after"] == "60"

    clock[0] += 60
    assert client.post("/ask").status_code == 200


def test_parallel_requests_cannot_pass_the_rate_limit():
    user = users.register("alice", PASSWORD)
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(user_limits.check_and_record_request, [user.id] * 20))
    assert results.count(None) == config.RATE_LIMIT_PER_MINUTE


def test_budget_reached():
    client = login()
    use_up_budget()
    response = client.post("/ask")
    assert response.status_code == 429
    assert "daily budget" in response.json()["detail"]
    assert response.headers["retry-after"] == str(12 * 3600)


def test_new_day_resets_the_budget(clock):
    client = login()
    use_up_budget()
    assert client.post("/ask").status_code == 429

    clock[0] += 12 * 3600  # 00:00 UTC
    assert client.get("/usage").json()["cost_usd"] == 0
    assert client.post("/ask").status_code == 200


def test_new_login_does_not_reset_the_limits():
    use_up_rate_limit(login())
    assert login().post("/ask").status_code == 429

    use_up_budget()
    assert "daily budget" in login().post("/ask").json()["detail"]


def test_users_are_independent():
    alice, bob = login("alice"), login("bob")
    use_up_rate_limit(alice)
    use_up_budget("alice")
    assert alice.post("/ask").status_code == 429
    assert bob.post("/ask").status_code == 200
    assert bob.get("/usage").json()["cost_usd"] < config.USER_DAILY_BUDGET_USD


def test_usage(clock):
    client = login()
    budget = config.USER_DAILY_BUDGET_USD
    assert client.get("/usage").json() == {"cost_usd": 0, "budget_usd": budget, "remaining_usd": budget}

    client.post("/ask")
    cost = 1000 * config.PRICES_PER_1M[config.LLM_MODEL]["output"] / 1_000_000
    body = client.get("/usage").json()
    assert body["cost_usd"] == pytest.approx(cost)
    assert body["remaining_usd"] == pytest.approx(budget - cost)

    use_up_budget()
    assert client.get("/usage").json()["remaining_usd"] == 0


def test_usage_does_not_count_as_a_request():
    client = login()
    for _ in range(config.RATE_LIMIT_PER_MINUTE * 2):
        assert client.get("/usage").status_code == 200
    use_up_rate_limit(client)


def test_cost_is_saved_when_a_later_step_fails():
    client = login()
    assert client.post("/fail").status_code == 500
    assert client.get("/usage").json()["cost_usd"] > 0


def test_events_belong_to_the_user():
    login().post("/ask")
    events = [json.loads(line) for line in config.EVENTS_FILE.read_text().splitlines()]
    call = next(event for event in events if event["type"] == "llm_call")
    assert call["user_hash"] == user_hash(1)
    assert call["request_id"]
