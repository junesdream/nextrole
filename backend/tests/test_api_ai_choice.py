"""Model choice and own OpenRouter key in the API (SQLite in tmp_path, fake paid calls, no API calls)."""
import contextvars
import logging
from types import SimpleNamespace

import httpx
import openai
import pytest
from fastapi.testclient import TestClient

from nextrole import agent, analysis, config, profiles, users
from nextrole.api import ai_choice, auth, knowledge, plan_steps, profile
from nextrole.api.main import app
from nextrole.learning_plans import PlanChoice
from nextrole.llm import get_llm
from nextrole.monitoring import logger
from nextrole.pipeline import scheduler
from nextrole.rag import retriever
from nextrole.runtime import current_model, get_api_key, redact, use_session

PASSWORD = "correct horse 42"
KEY = "my-own-key-1234567890"  # no "sk-" prefix: only removing the exact value hides it
MODEL = "google/gemini-3.8-flash"
HEADERS = {ai_choice.KEY_HEADER: KEY, ai_choice.MODEL_HEADER: MODEL}

# Every endpoint that costs money
PAID = [
    ("/profile/extract", {"cv_text": "Python"}),
    ("/skill-gap", {}),
    ("/learning-plan", {}),
    ("/chat", {"message": "What next?"}),
    ("/knowledge/search", {"question": "Which skills?"}),
    ("/live-updates/run", None),
    ("/learning-plan/steps/1/resources/search", {"plan_id": "abc"}),
]


@pytest.fixture(autouse=True)
def seen(tmp_path, monkeypatch):
    """Every paid call records (model, key) and then fails with the key in its message."""
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "SCHEDULE_FILE", tmp_path / "schedule.json")
    monkeypatch.setattr(config, "SCHEDULE_HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client uses http
    auth._attempts.clear()
    calls: list[tuple[str, str]] = []

    def paid_call(*args, **kwargs):
        calls.append((current_model(), get_api_key()))
        raise RuntimeError(f"the provider rejected {get_api_key()}")

    monkeypatch.setattr(profile, "extract_skills", paid_call)
    monkeypatch.setattr(analysis, "map_to_esco", paid_call)
    monkeypatch.setattr(agent, "build_agent", paid_call)
    monkeypatch.setattr(knowledge, "multi_query_search", paid_call)
    monkeypatch.setattr(scheduler.live_update, "run", paid_call)
    monkeypatch.setattr(scheduler, "build_digest", lambda role, since: [])
    monkeypatch.setattr(plan_steps, "_step", lambda *args: (None, SimpleNamespace(skill="Docker")))
    monkeypatch.setattr(plan_steps, "find_resources", paid_call)
    return calls


def login() -> TestClient:
    client = TestClient(app, raise_server_exceptions=False)
    response = client.post("/auth/register", json={"username": "alice", "password": PASSWORD})
    assert response.status_code == 200
    user = users.login("alice", PASSWORD)
    profiles.save_profile(user.id, "Web developer", "my CV", ["Python"], True, False)
    return client


def test_models_are_those_of_streamlit():
    body = TestClient(app).get("/models").json()
    assert {m["label"]: m["id"] for m in body["models"]} == config.AVAILABLE_MODELS
    assert body["default"] == config.LLM_MODEL


@pytest.mark.parametrize("path, body", PAID)
def test_key_and_model_reach_every_paid_call(seen, path, body):
    login().post(path, json=body, headers=HEADERS)
    assert seen == [(MODEL, KEY)]


@pytest.mark.parametrize("path, body", PAID)
def test_own_key_works_without_a_server_key(seen, monkeypatch, path, body):
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", None)
    client = login()
    assert client.post(path, json=body).status_code == 503
    assert seen == []
    client.post(path, json=body, headers=HEADERS)
    assert seen == [(MODEL, KEY)]


def test_the_key_of_a_request_is_not_kept(seen):
    client = login()
    client.post("/skill-gap", json={}, headers=HEADERS)
    client.post("/skill-gap", json={})
    assert seen[1] == (config.LLM_MODEL, "test-key")


@pytest.mark.parametrize("path, body", PAID)
@pytest.mark.parametrize("header, value, message", [
    (ai_choice.MODEL_HEADER, "openai/gpt-5-pro", ai_choice.BAD_MODEL),
    (ai_choice.KEY_HEADER, "secret key with spaces", ai_choice.BAD_KEY),
    (ai_choice.KEY_HEADER, "k" * 201, ai_choice.BAD_KEY),
])
def test_bad_choice_is_rejected_before_any_call(seen, path, body, header, value, message):
    response = login().post(path, json=body, headers={header: value})
    assert response.status_code == 400 and response.json() == {"detail": message}  # no echo of the value
    assert seen == []


@pytest.mark.parametrize("path, body", PAID)
def test_key_is_never_returned_logged_or_stored(tmp_path, monkeypatch, caplog, path, body):
    monkeypatch.setattr(logger, "propagate", True)  # so caplog sees the records
    client = login()
    with caplog.at_level(logging.DEBUG):
        response = client.post(path, json=body, headers=HEADERS)
    assert KEY not in response.text
    assert KEY not in caplog.text
    for file in tmp_path.rglob("*"):  # database, events, schedule history
        if file.is_file():
            assert KEY.encode() not in file.read_bytes(), file.name
    assert KEY not in client.get("/learning-plan").text
    assert KEY not in client.get("/live-updates").text


def test_refused_key_has_a_clear_message(monkeypatch):
    def refused(skills):
        request = httpx.Request("POST", config.OPENROUTER_BASE_URL)
        raise openai.AuthenticationError("no", response=httpx.Response(401, request=request), body=None)

    monkeypatch.setattr(analysis, "map_to_esco", refused)
    response = login().post("/skill-gap", json={}, headers=HEADERS)
    assert response.status_code == 502 and response.json()["detail"] == ai_choice.REFUSED


def test_llm_and_embeddings_are_built_with_the_request_key():
    def check():
        use_session(MODEL, KEY)
        llm, embeddings = get_llm(), retriever.get_embeddings()
        assert llm.model_name == MODEL
        assert llm.openai_api_key.get_secret_value() == KEY
        assert embeddings.openai_api_key.get_secret_value() == KEY
        assert embeddings.model == config.EMBEDDING_MODEL  # the model choice never changes it

    contextvars.copy_context().run(check)


def test_redact():
    def check():
        use_session(None, KEY)
        assert redact(f"bad {KEY} and test-key and sk-or-v1-abc") == "bad *** and *** and sk-***"
        assert redact("a task-based plan") == "a task-based plan"

    contextvars.copy_context().run(check)


def test_choice_does_not_show_the_key():
    assert KEY not in repr(ai_choice.AiChoice(model=MODEL, api_key=KEY))


def test_a_plan_is_kept_per_model():
    default = PlanChoice(language="English")
    assert default.key == '["English", null, []]'  # plans saved earlier are still found
    assert PlanChoice(language="English", model=MODEL).key != default.key
