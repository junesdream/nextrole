"""Logout / login must not leak one user's data into the next session (users.db in tmp_path, no API calls)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from nextrole import config, users

APP = str(Path(__file__).resolve().parents[1] / "src" / "nextrole" / "app.py")
PASSWORD = "password123"
# Session keys that hold one user's data (profile, chat, results, caches, memory widgets, API key)
USER_DATA_KEYS = [
    "cv_text", "target_role", "messages", "analysis", "learning_plan", "analysis_cache", "plan_cache",
    "context7_proposals", "remember_cv", "memory_value_note", "user_api_key",
]


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")


def test_reset_session_keeps_only_per_session_limits():
    state = {key: "x" for key in USER_DATA_KEYS} | {
        "user_id": 1, "username": "alice", "usage": "tracker", "request_times": [1.0], "auth_times": [2.0],
        "model": "openai/gpt-5-mini", "language": "Deutsch", "c7_title_1:Java_/x": "My link",
    }
    removed = users.reset_session(state)
    assert set(state) == users.SESSION_KEEP
    assert "cv_text" in removed and "user_id" in removed and "c7_title_1:Java_/x" in removed


def login(at: AppTest, username: str) -> None:
    at.sidebar.radio[0].set_value("Log in").run()
    fields = {t.label: t for t in at.sidebar.text_input}
    fields["Username"].set_value(username)
    fields["Password"].set_value(PASSWORD)
    next(b for b in at.sidebar.button if b.label == "Log in").click().run()
    assert not at.exception, at.exception


def logout(at: AppTest) -> None:
    next(b for b in at.sidebar.button if b.label == "Log out").click().run()
    assert not at.exception, at.exception


def header(at: AppTest) -> list[str]:
    return [c.value for c in at.caption if c.value.startswith("👤")]


def test_logout_then_login_as_other_user_leaks_nothing():
    alice = users.register("alice", PASSWORD)
    users.register("bob", PASSWORD)
    users.save_profile(alice.id, "Data engineer", "Alice's CV", remember_role=True, remember_cv=True)
    users.upsert_memory(alice.id, "language", "Deutsch", source="chat")

    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    assert header(at) == ["👤 Guest"]

    # A guest's data does not carry over into an account either
    at.session_state["cv_text"] = "Guest CV"
    login(at, "alice")
    assert header(at) == ["👤 Signed in as alice"]
    assert at.session_state["cv_text"] == "Alice's CV"  # loaded from Alice's account, not the guest's
    assert at.session_state["language"] == "Deutsch"

    # Alice works in the app: chat, results, caches, widget state, own API key
    for key in USER_DATA_KEYS:
        if key not in ("cv_text", "target_role"):
            at.session_state[key] = f"alice-{key}"

    logout(at)
    assert header(at) == ["👤 Guest"]
    for key in [*USER_DATA_KEYS, "user_id", "username"]:
        assert key not in at.session_state or not at.session_state[key], key
    assert at.session_state["language"] == "English"  # back to the default, not Alice's saved language

    login(at, "bob")
    assert header(at) == ["👤 Signed in as bob"]
    for key in USER_DATA_KEYS:
        value = at.session_state[key] if key in at.session_state else None
        assert not value or "alice" not in str(value).lower(), key
    assert "cv_text" not in at.session_state and "target_role" not in at.session_state  # Bob has no profile
