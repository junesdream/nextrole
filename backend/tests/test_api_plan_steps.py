"""Tests for Context7 resources and GitHub issues of plan steps (all external calls are faked)."""
import httpx
import pytest
from test_api_learning_plan import fake_llm_call, fakes, login  # noqa: F401 - fakes is an autouse fixture

from nextrole import config
from nextrole.api import plan_steps
from nextrole.integrations import github_issues
from nextrole.integrations.context7 import (
    DocsSnippet,
    LibraryCandidate,
    ResourceProposal,
)

DOCKER = LibraryCandidate(title="Docker", library_id="/docker/docs", url="https://context7.com/docker/docs")


def with_plan():
    client = login()
    plan = client.post("/learning-plan", json={}).json()["result"]
    return client, plan["plan_id"]


@pytest.fixture
def context7(monkeypatch):
    def find(skill, run_config=None):
        fake_llm_call(run_config)
        return ResourceProposal(skill=skill, library_name="Docker", candidates=[DOCKER], status="found")

    monkeypatch.setattr(plan_steps, "find_resources", find)
    monkeypatch.setattr(
        plan_steps, "fetch_snippet", lambda c, skill: DocsSnippet(library_id=c.library_id, snippet="Run containers.")
    )


def test_resources_are_proposed_and_added_once(context7):
    client, plan_id = with_plan()
    url = "/learning-plan/steps/1/resources"
    before = client.get("/usage").json()["cost_usd"]
    proposal = client.post(f"{url}/search", json={"plan_id": plan_id}).json()
    assert proposal["libraries"][0]["library_id"] == "/docker/docs"
    assert client.get("/usage").json()["cost_usd"] > before

    params = {"plan_id": plan_id, "library_id": "/docker/docs"}
    assert client.get(f"{url}/snippet", params=params).json()["snippet"] == "Run containers."
    assert client.post(url, json={**params, "library_id": "/evil/site"}).status_code == 404

    body = client.post(url, json={**params, "title": "Docs"}).json()
    assert body["result"]["steps"][0]["resources"][0] == {"title": "Docs", "url": DOCKER.url, "library": "Docker"}
    assert "Docs <https://context7.com/docker/docs>" in client.get("/learning-plan/export/csv").text


def test_failed_search_hides_the_details(monkeypatch):
    monkeypatch.setattr(
        plan_steps, "find_resources",
        lambda skill, run_config=None: ResourceProposal(skill=skill, status="error", error="secret detail"),
    )
    client, plan_id = with_plan()
    response = client.post("/learning-plan/steps/1/resources/search", json={"plan_id": plan_id})
    assert response.json()["status"] == "error" and "secret detail" not in response.text


def test_outdated_page_and_unknown_step():
    client, plan_id = with_plan()
    assert client.post("/learning-plan/steps/1/resources/search", json={"plan_id": "old"}).status_code == 409
    assert client.post("/learning-plan/steps/9/resources/search", json={"plan_id": plan_id}).status_code == 404


def test_github_issue_is_created_once(monkeypatch):
    issues = []

    def handle(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json=issues)
        issues.append({"number": 1, "html_url": "https://github.com/o/r/issues/1", "title": "Learn: docker",
                       "body": request.content.decode()})
        return httpx.Response(201, json=issues[-1])

    monkeypatch.setattr(config, "GITHUB_TOKEN", "t")
    monkeypatch.setattr(config, "GITHUB_REPO", "o/r")
    monkeypatch.setattr(github_issues, "TRANSPORT", httpx.MockTransport(handle))
    client, plan_id = with_plan()
    body = {"plan_id": plan_id, "title": "Learn: docker", "body": "text"}

    for _ in range(2):
        response = client.post("/learning-plan/steps/1/issue", json=body)
        assert response.json()["result"]["steps"][0]["issue"]["number"] == 1
    assert len(issues) == 1


def test_github_off():
    client, plan_id = with_plan()
    response = client.post("/learning-plan/steps/1/issue", json={"plan_id": plan_id, "body": "text"})
    assert response.status_code == 400
