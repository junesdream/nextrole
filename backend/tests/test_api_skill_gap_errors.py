"""A refused embedding call: clear 502 and a traceback in the server log (no API calls)."""
import logging

import httpx
import openai
from fastapi.testclient import TestClient

from nextrole import config, profiles
from nextrole.api import auth
from nextrole.api.main import app
from nextrole.rag import retriever

CREDENTIALS = {"username": "alice", "password": "correct horse 42"}


class RefusingEmbeddings:
    def embed_documents(self, texts):
        request = httpx.Request("POST", f"{config.OPENROUTER_BASE_URL}/embeddings")
        raise openai.PermissionDeniedError(
            f"quoted input: {texts}",
            response=httpx.Response(403, request=request),
            body={"message": "Key sk-or-secret123 may not use this model"},
        )


def test_refused_embedding_call(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    monkeypatch.setattr(config, "COOKIE_SECURE", False)
    monkeypatch.setattr(retriever, "get_store", lambda name: None)
    monkeypatch.setattr(retriever, "get_embeddings", RefusingEmbeddings)
    monkeypatch.setattr(logging.getLogger("nextrole"), "propagate", True)  # so caplog sees the records
    auth._attempts.clear()
    client = TestClient(app)
    user_id = client.post("/auth/register", json=CREDENTIALS).json()["id"]
    profiles.save_profile(user_id, "Web developer", "my secret CV", ["Cobol"], True, False)

    response = client.post("/skill-gap", json={})

    assert response.status_code == 502 and "refused" in response.json()["detail"]
    log = caplog.text
    assert "PermissionDeniedError (HTTP 403: Key sk-*** may not use this model)" in log
    assert "embed_documents" in log  # the stack
    for private in ("secret123", "my secret CV", "Cobol"):
        assert private not in log
