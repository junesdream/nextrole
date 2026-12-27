"""Guests and server settings: no user data without login, closed registration, no API key."""
import pytest
from fastapi.testclient import TestClient

from nextrole import config, users
from nextrole.api import auth
from nextrole.api.main import app

PASSWORD = "correct horse 42"
ALICE = {"username": "alice", "password": PASSWORD}


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client uses http
    auth._attempts.clear()


@pytest.mark.parametrize("method, path", [
    ("get", "/auth/me"),
    ("get", "/usage"),
    ("get", "/profile"),
    ("put", "/profile"),
    ("post", "/profile/extract"),
    ("post", "/skill-gap"),
    ("get", "/learning-plan"),
    ("post", "/learning-plan"),
    ("get", "/learning-plan/export/json"),
    ("get", "/chat"),
    ("post", "/chat"),
    ("get", "/chat/export/json"),
    ("get", "/memory"),
    ("delete", "/memory"),
    ("get", "/analytics"),
])
def test_guests_get_no_user_data(method, path):
    assert TestClient(app).request(method, path, json={}).status_code == 401


def test_closed_registration_keeps_login_working(monkeypatch):
    users.register("alice", PASSWORD)
    monkeypatch.setattr(config, "REGISTRATION_CLOSED", True)
    client = TestClient(app)

    response = client.post("/auth/register", json={"username": "bob", "password": PASSWORD})
    assert response.status_code == 403
    assert response.json() == {"detail": "Registration is closed on this server."}
    assert "set-cookie" not in response.headers
    assert users.login("bob", PASSWORD) is None
    assert client.post("/auth/login", json=ALICE).status_code == 200


def test_starts_without_api_key_and_paid_actions_say_why(monkeypatch):
    monkeypatch.setattr(config, "OPENROUTER_API_KEY", None)
    with TestClient(app) as client:  # runs the startup
        assert client.get("/health").status_code == 200
        assert client.post("/auth/register", json=ALICE).status_code == 200
        assert client.get("/profile").status_code == 200

        # More often than the rate limit: a refused request does not count
        for _ in range(config.RATE_LIMIT_PER_MINUTE + 1):
            response = client.post("/profile/extract", json={"cv_text": "Python"})
            assert response.status_code == 503
            assert "no OpenRouter API key" in response.json()["detail"]
