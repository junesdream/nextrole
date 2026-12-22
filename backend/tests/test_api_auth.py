"""Tests for the auth endpoints (SQLite in tmp_path, no API calls)."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from nextrole import config, users
from nextrole.api import auth
from nextrole.api.main import app

PASSWORD = "correct horse 42"
ALICE = {"username": "alice", "password": PASSWORD}


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    path = tmp_path / "users.db"
    monkeypatch.setattr(config, "USERS_DB", path)
    monkeypatch.setattr(config, "COOKIE_SECURE", False)  # the test client uses http
    auth._attempts.clear()  # every test starts with a fresh rate limit
    return path


@pytest.fixture
def client():
    return TestClient(app)


def test_register_sets_the_cookie_and_stores_only_the_token_hash(client, db):
    response = client.post("/auth/register", json=ALICE)
    assert response.status_code == 200
    assert response.json() == {"id": 1, "username": "alice"}

    cookie = response.headers["set-cookie"].lower()
    for part in ("httponly", "samesite=lax", "path=/", f"max-age={config.SESSION_DAYS * 24 * 3600}"):
        assert part in cookie
    assert "secure" not in cookie

    token = client.cookies[config.SESSION_COOKIE]
    stored = sqlite3.connect(db).execute("SELECT token_hash FROM sessions").fetchone()[0]
    assert stored != token and len(stored) == 64


def test_secure_cookie_can_be_switched_on(client, monkeypatch):
    monkeypatch.setattr(config, "COOKIE_SECURE", True)
    assert "secure" in client.post("/auth/register", json=ALICE).headers["set-cookie"].lower()


def test_login_me_logout(client):
    users.register("alice", PASSWORD)
    assert client.get("/auth/me").status_code == 401

    assert client.post("/auth/login", json=ALICE).json() == {"id": 1, "username": "alice"}
    assert client.get("/auth/me").json() == {"id": 1, "username": "alice"}
    token = client.cookies[config.SESSION_COOKIE]

    assert client.post("/auth/logout").status_code == 204
    assert config.SESSION_COOKIE not in client.cookies
    # The session is gone on the server, not only the cookie in the browser
    client.cookies.set(config.SESSION_COOKIE, token)
    assert client.get("/auth/me").status_code == 401


@pytest.mark.parametrize("username, password", [
    ("alice", "wrong password"),
    ("nobody", PASSWORD),
    ("alice", "x" * 100),  # longer than bcrypt accepts
])
def test_failed_login(client, username, password):
    users.register("alice", PASSWORD)
    response = client.post("/auth/login", json={"username": username, "password": password})
    assert response.status_code == 401
    assert response.json() == {"detail": users.LOGIN_FAILED}
    assert "set-cookie" not in response.headers


def test_register_errors_are_400(client):
    users.register("alice", PASSWORD)
    response = client.post("/auth/register", json=ALICE)
    assert response.status_code == 400 and "already taken" in response.json()["detail"]
    assert client.post("/auth/register", json={"username": "bob", "password": "short"}).status_code == 400


def test_invalid_body_does_not_return_the_password(client):
    response = client.post("/auth/login", json={"password": PASSWORD})  # no username
    assert response.status_code == 422
    assert PASSWORD not in response.text


def test_expired_session(client, monkeypatch):
    monkeypatch.setattr(config, "SESSION_DAYS", -1)  # expires in the past
    response = client.post("/auth/register", json=ALICE)
    # The client drops an expired cookie itself, so send the token by hand
    token = response.headers["set-cookie"].split(";")[0].split("=", 1)[1]
    client.cookies.set(config.SESSION_COOKIE, token)
    assert client.get("/auth/me").status_code == 401


def test_rate_limit_per_ip(client):
    for _ in range(config.RATE_LIMIT_PER_MINUTE):
        assert client.post("/auth/login", json=ALICE).status_code == 401
    response = client.post("/auth/login", json=ALICE)
    assert response.status_code == 429 and int(response.headers["retry-after"]) > 0
    assert client.post("/auth/register", json=ALICE).status_code == 429  # shared limit

    other = TestClient(app, client=("10.0.0.2", 50000))
    assert other.post("/auth/login", json=ALICE).status_code == 401
