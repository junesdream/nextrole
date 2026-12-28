"""GitHub issues from plan steps: draft, create, no duplicates, clear errors (fake GitHub, no real API)."""
import json
import threading
import time
from pathlib import Path

import httpx
import pytest

from nextrole import agent, config
from nextrole.integrations import github_issues
from nextrole.integrations.github_issues import (
    GitHubConfigError,
    IssueContext,
    create_issue,
    create_issue_safely,
    error_message,
    find_issue_by_key,
    idempotency_key,
    issue_body,
)
from nextrole.resilience import is_tool_error
from nextrole.tools.learning_plan import LearningPlan, PlanStep

TOKEN = "github_pat_test_SECRET_123"
REPO = "junesdream/nextrole-test"
ROLE = "Web developer"
OCCUPATION = "Web and multimedia developers"
DELIVERABLES = ["GitHub repo with README", "deployed demo page"]


class FakeGitHub:
    """The issues endpoints of one repo; records every request."""

    def __init__(self) -> None:
        self.issues: list[dict] = []
        self.requests: list[httpx.Request] = []
        self.status: int | None = None  # answer every request with this error status
        self.headers: dict[str, str] = {}
        self.post_delay = 0.0  # the issue is stored, but the answer comes this late
        self.post_done = threading.Event()

    @property
    def posts(self) -> list[httpx.Request]:
        return [r for r in self.requests if r.method == "POST"]

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.headers["Authorization"] == f"Bearer {TOKEN}"
        assert request.url.path == f"/repos/{REPO}/issues"
        if self.status:
            return httpx.Response(self.status, headers=self.headers, json={"message": "Bad credentials"})
        if request.method == "GET":
            label = request.url.params["labels"]
            page, per_page = int(request.url.params["page"]), int(request.url.params["per_page"])
            matching = [i for i in self.issues if label in [lbl["name"] for lbl in i["labels"]]]
            return httpx.Response(200, json=matching[(page - 1) * per_page: page * per_page])
        data = json.loads(request.content)
        number = len(self.issues) + 1
        issue = {
            "number": number, "html_url": f"https://github.com/{REPO}/issues/{number}", "title": data["title"],
            "body": data["body"], "state": "open", "labels": [{"name": name} for name in data["labels"]],
        }
        self.issues.append(issue)
        time.sleep(self.post_delay)
        self.post_done.set()
        return httpx.Response(201, json=issue)


@pytest.fixture
def github(monkeypatch) -> FakeGitHub:
    fake = FakeGitHub()
    monkeypatch.setattr(config, "GITHUB_TOKEN", TOKEN)
    monkeypatch.setattr(config, "GITHUB_REPO", REPO)
    monkeypatch.setattr(github_issues, "TRANSPORT", httpx.MockTransport(fake.handler))
    return fake


def events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def step(skill: str = "javascript", evidence: list[int] | None = None) -> PlanStep:
    ids = [918] if evidence is None else evidence
    return PlanStep(skill=skill, why="Every web team uses it.", action="Build a to-do app.",
                    deliverables=DELIVERABLES, duration_weeks=3, evidence_ad_ids=ids,
                    evidence_status="found" if ids else "none")


# --- Module: key, body, create, find ---

def test_idempotency_key_is_short_and_stable():
    key = idempotency_key("guest", ROLE, "javascript")
    assert len(key) == github_issues.KEY_CHARS and int(key, 16) >= 0
    assert key == idempotency_key("guest", " web DEVELOPER ", " JavaScript ")  # role and skill normalized
    assert key != idempotency_key("guest", ROLE, "git")
    assert key != idempotency_key("guest", "Data engineer", "javascript")
    assert key != idempotency_key("other user", ROLE, "javascript")


def test_regenerated_plan_with_the_same_skill_finds_the_issue(github):
    # Two plans for the same user, role and skill, but different LLM text (e.g. another language or model)
    first_plan = LearningPlan(summary="Plan A.", steps=[step("javascript")])
    second_plan = LearningPlan(summary="Plan B, regenerated.", steps=[PlanStep(
        skill=" JavaScript ", why="Other wording.", action="Build a quiz app.", deliverables=["quiz app"],
        duration_weeks=5, evidence_ad_ids=[],
    )])
    first_key = idempotency_key("guest", ROLE, first_plan.steps[0].skill)
    second_key = idempotency_key("guest", " web developer", second_plan.steps[0].skill)
    assert first_key == second_key

    first = create_issue("Learn: javascript", issue_body(first_plan.steps[0], ROLE, OCCUPATION), first_key)
    second = create_issue("Learn: JavaScript", issue_body(second_plan.steps[0], ROLE, OCCUPATION), second_key)
    assert first.created is True
    assert (second.created, second.number) == (False, first.number)  # "Already exists"
    assert len(github.posts) == 1


def test_body_has_a_checklist_and_the_evidence():
    body = issue_body(step(), ROLE, OCCUPATION)
    assert "- [ ] GitHub repo with README\n- [ ] deployed demo page" in body
    assert "## Why\nEvery web team uses it." in body and "## Action\nBuild a to-do app." in body
    assert "## Evidence\nad 918" in body
    assert "nextrole-key" not in body  # the marker is added on create
    assert "## Evidence\nno supporting ad" in issue_body(step(evidence=[]), ROLE, OCCUPATION)


def test_create_posts_label_and_marker(github):
    issue = create_issue("Learn: javascript", "Body", "abc123")
    assert issue.created and issue.number == 1 and issue.url.endswith("/issues/1")
    [post] = github.posts
    data = json.loads(post.content)
    assert data["labels"] == ["nextrole"]
    assert data["body"] == "Body\n\n<!-- nextrole-key: abc123 -->"


def test_existing_issue_is_returned_instead_of_a_second_one(github):
    first = create_issue("Learn: javascript", "Body", "abc123")
    second = create_issue("Learn: javascript (edited)", "Other body", "abc123")
    assert len(github.posts) == 1
    assert (second.number, second.created) == (first.number, False)


def test_find_searches_all_nextrole_issues_by_marker(github):
    create_issue("Learn: css", "Body", "key-css")
    github.issues[0]["state"] = "closed"  # closed issues count too
    assert find_issue_by_key("key-css").number == 1
    assert find_issue_by_key("key-git") is None
    params = github.requests[-1].url.params
    assert (params["labels"], params["state"]) == ("nextrole", "all")


def test_retry_after_a_timeout_finds_the_issue(github, monkeypatch, events_file):
    # GitHub stores the issue, but the answer comes after our timeout
    monkeypatch.setattr(config, "TOOL_TIMEOUT_S", 0.2)
    github.post_delay = 0.6
    first = create_issue_safely("Learn: git", "Body", "key-git")
    assert is_tool_error(first) and first["retryable"] and "(timeout)" in first["reason"]
    assert "Retrying is safe" in error_message(first)

    assert github.post_done.wait(3)
    with github_issues._lock_for("key-git"):  # the first attempt has finished
        pass
    github.post_delay = 0
    second = create_issue_safely("Learn: git", "Body", "key-git")
    assert not is_tool_error(second) and second.created is False
    assert len(github.posts) == 1  # no duplicate
    assert [e["outcome"] for e in events(events_file) if e["type"] == "github_issue"] == ["error", "exists"]


def test_401_gives_a_clear_error_and_never_shows_the_token(github, events_file):
    github.status = 401
    result = create_issue_safely("Learn: git", "Secret body text", "key-git")
    assert is_tool_error(result) and result["retryable"] is False
    message = error_message(result)
    assert message.startswith("GitHub rejected the token (401)") and "GITHUB_TOKEN" in message
    logged = events_file.read_text(encoding="utf-8")
    assert TOKEN not in message and TOKEN not in logged and "Secret body text" not in logged
    [event] = [e for e in events(events_file) if e["type"] == "github_issue"]
    assert (event["outcome"], event["retryable"]) == ("error", False)


@pytest.mark.parametrize(("status", "headers", "start", "retryable"), [
    (403, {}, "The token may not create issues", False),
    (403, {"x-ratelimit-remaining": "0"}, "GitHub rate limit reached", True),
    (404, {}, f"Repository {REPO} not found", False),
    (422, {}, "GitHub rejected the issue (422)", False),
    (429, {}, "GitHub rate limit reached", True),
    (502, {}, "GitHub is not available right now", True),
])
def test_status_codes_give_clear_errors(github, status, headers, start, retryable):
    github.status, github.headers = status, headers
    result = create_issue_safely("Learn: git", "Body", "key-git")
    assert error_message(result).startswith(start)
    assert result["retryable"] is retryable


def test_missing_settings_are_a_config_error(monkeypatch):
    monkeypatch.setattr(config, "GITHUB_TOKEN", None)
    assert not github_issues.is_configured()
    with pytest.raises(GitHubConfigError, match="GITHUB_TOKEN and GITHUB_REPO"):
        create_issue("Learn: git", "Body", "key-git")


def test_created_and_existing_are_logged_without_content(github, events_file):
    create_issue_safely("Learn: git", "Private body", "key-git")
    create_issue_safely("Learn: git", "Private body", "key-git")
    logged = [e for e in events(events_file) if e["type"] == "github_issue"]
    assert [e["outcome"] for e in logged] == ["created", "exists"]
    text = events_file.read_text(encoding="utf-8")
    assert "Private body" not in text and "Learn: git" not in text and TOKEN not in text


# --- Chat: the agent only drafts ---

PLAN = LearningPlan(summary="Two steps.", steps=[step("javascript"), step("git", evidence=[])])


def plan_context() -> IssueContext:
    return IssueContext(
        target_role=ROLE, occupation=OCCUPATION, steps=tuple(PLAN.steps), gap_skills=("javascript", "git")
    )


def test_propose_tool_only_drafts(github):
    token = agent._issue_context.set(plan_context())
    try:
        from_plan = agent.propose_github_issue.invoke({"skill": "JavaScript"})
        without_step = agent.propose_github_issue.invoke({"skill": "docker"})
    finally:
        agent._issue_context.reset(token)
    # Same title and body as the learning plan for this step; the ESCO name from the gap is the key's skill
    assert from_plan == {
        "skill": "javascript", "title": "Learn: javascript", "body": issue_body(PLAN.steps[0], ROLE, OCCUPATION),
    }
    assert without_step["title"] == "Learn: docker" and "## Goal" in without_step["body"]
    assert github.requests == []  # no HTTP call


def test_agent_has_no_tool_that_creates_issues():
    names = sorted(t.name for t in agent.TOOLS)
    assert [n for n in names if "issue" in n or "create" in n or "github" in n] == ["propose_github_issue"]
    assert agent.propose_github_issue.description.startswith(
        "Drafts a GitHub issue for a skill. Does not create it; the user must confirm in the UI."
    )
    assert not hasattr(agent, "create_issue") and not hasattr(agent, "create_issue_safely")
