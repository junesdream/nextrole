"""GitHub issues from plan steps: preview, confirm, no duplicates, clear errors (fake GitHub, no real API)."""
import json
import threading
import time
from pathlib import Path

import httpx
import pytest
from langchain_core.messages import AIMessage
from streamlit.testing.v1 import AppTest

from nextrole import agent, config
from nextrole.analysis import AnalysisResult
from nextrole.evaluation.failure_check import FakeChatModel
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
from nextrole.tools.cv_skills import ExtractedSkills
from nextrole.tools.esco_mapping import EscoMapping
from nextrole.tools.job_search import JobHit, JobSearchResult
from nextrole.tools.learning_plan import LearningPlan, PlanStep
from nextrole.tools.occupation import OccupationRequirements
from nextrole.tools.skill_coverage import SkillCoverage
from nextrole.tools.skill_gap import SkillGap

APP = str(Path(__file__).resolve().parents[1] / "src" / "nextrole" / "app.py")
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
    return PlanStep(skill=skill, why="Every web team uses it.", action="Build a to-do app.",
                    deliverables=DELIVERABLES, duration_weeks=3, evidence_ad_ids=[918] if evidence is None else evidence)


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


# --- Plan page ---

def analysis() -> AnalysisResult:
    return AnalysisResult(
        target_role=ROLE,
        extracted=ExtractedSkills(skills=["Python"]),
        mapping=EscoMapping(matches=[]),
        occupation=OccupationRequirements(
            query=ROLE, occupation=OCCUPATION, esco_id=2513, match_score=0.8, ad_count=100,
            required=["javascript", "git"], optional=[], votes={OCCUPATION: 16},
        ),
        coverage=SkillCoverage(covered=[]),
        gap=SkillGap(have=[], missing=["javascript", "git"], optional_missing=[]),
        jobs=JobSearchResult(query=ROLE, hits=[
            JobHit(ad_id=918, esco_label=OCCUPATION, score=0.3, snippet="We need JS…"),
        ]),
        step_durations={},
    )


PLAN = LearningPlan(summary="Two steps.", steps=[step("javascript"), step("git", evidence=[])])
KEY = idempotency_key("guest", ROLE, "javascript")  # guest session, first step


def open_page(tmp_path) -> AppTest:
    """Skill gap & plan page of a guest with a finished analysis and plan."""
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["user_api_key"] = "test-key"  # the app needs a key; nothing calls the LLM
    at.session_state["cv_text"] = "Python"
    at.session_state["target_role"] = ROLE
    at.run()
    language = at.session_state["language"]
    at.session_state["analysis"] = analysis()
    at.session_state["learning_plan"] = PLAN.model_copy(deep=True)
    at.session_state["analysis_profile"] = ("Python", ROLE, language, at.session_state["model"])
    at.session_state["plan_cache"] = {("Python", ROLE, language, ()): at.session_state["learning_plan"]}
    at.switch_page("ui/plan.py").run()
    assert not at.exception, at.exception
    return at


@pytest.fixture
def page(tmp_path, monkeypatch) -> AppTest:
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    return open_page(tmp_path)


def create_buttons(at: AppTest) -> list:
    return [b for b in at.button if b.label == "Create GitHub issue"]


def click(at: AppTest, label: str) -> None:
    next(b for b in at.button if b.label == label).click().run()
    assert not at.exception, at.exception


def preview(at: AppTest) -> None:
    at.button(key=f"gh_create_{KEY}").click().run()
    assert not at.exception, at.exception


def links(at: AppTest) -> list[str]:
    return [e.proto.url for e in at.get("link_button")]


@pytest.fixture
def configured_page(github, page) -> AppTest:
    page.run()  # draw again with the GitHub settings
    return page


def test_missing_token_disables_the_button(page, monkeypatch):
    monkeypatch.setattr(config, "GITHUB_TOKEN", None)
    page.run()
    buttons = create_buttons(page)
    assert len(buttons) == len(PLAN.steps) and all(b.disabled for b in buttons)
    assert any("GitHub issues are off" in i.value for i in page.info)
    assert "Two steps." in [m.value for m in page.markdown]  # the rest of the page works


def test_preview_makes_no_api_call(configured_page, github):
    preview(configured_page)
    assert configured_page.text_input(key=f"gh_title_{KEY}").value == "Learn: javascript"
    body = configured_page.text_area(key=f"gh_body_{KEY}").value
    assert "- [ ] GitHub repo with README" in body and "## Evidence\nad 918" in body
    assert github.requests == []

    click(configured_page, "Cancel")
    assert not any(b.label == "Confirm & create" for b in configured_page.button)
    assert github.requests == []


def test_confirm_creates_exactly_one_issue(configured_page, github):
    preview(configured_page)
    configured_page.text_input(key=f"gh_title_{KEY}").set_value("Learn JavaScript basics")
    click(configured_page, "Confirm & create")

    [post] = github.posts
    assert json.loads(post.content)["title"] == "Learn JavaScript basics"  # the corrected title
    url = f"https://github.com/{REPO}/issues/1"
    assert any(url in s.value and "created" in s.value for s in configured_page.success)
    assert links(configured_page) == [url]  # "Open issue" instead of "Create" for this step
    assert len(create_buttons(configured_page)) == len(PLAN.steps) - 1

    configured_page.run()  # later reruns: still one issue, link stays
    assert len(github.posts) == 1 and links(configured_page) == [url]


def test_second_confirm_while_the_first_runs_is_ignored(configured_page, github):
    preview(configured_page)
    # The first confirm is still running (guard set by its callback); the second click must not start another
    configured_page.session_state["github_pending"] = {KEY: time.time()}
    click(configured_page, "Confirm & create")
    assert len(github.posts) == 1
    assert links(configured_page) == [f"https://github.com/{REPO}/issues/1"]


def test_double_confirm_in_two_sessions_gives_one_issue(configured_page, github, tmp_path):
    other = open_page(tmp_path)  # e.g. a second tab: its own session, same guest + plan + step
    for at in (configured_page, other):
        preview(at)
        click(at, "Confirm & create")
    assert len(github.posts) == 1
    assert any("Already exists" in i.value for i in other.info)
    assert links(other) == links(configured_page) == [f"https://github.com/{REPO}/issues/1"]


def test_retry_on_the_page_after_a_timeout_finds_the_issue(configured_page, github, monkeypatch):
    monkeypatch.setattr(config, "TOOL_TIMEOUT_S", 0.2)
    github.post_delay = 0.6
    preview(configured_page)
    click(configured_page, "Confirm & create")
    assert any("did not answer in time" in e.value for e in configured_page.error)
    assert links(configured_page) == []  # the preview stays open for a retry

    assert github.post_done.wait(3)
    with github_issues._lock_for(KEY):  # the first attempt has finished in the background
        pass
    github.post_delay = 0
    click(configured_page, "Confirm & create")
    assert len(github.posts) == 1
    assert any("Already exists" in i.value for i in configured_page.info)


def test_401_shows_a_clear_error_on_the_page(configured_page, github):
    github.status = 401
    preview(configured_page)
    click(configured_page, "Confirm & create")
    [error] = [e.value for e in configured_page.error]
    assert "GitHub rejected the token (401)" in error and TOKEN not in error
    assert any("Retrying will not help" in c.value for c in configured_page.caption)
    assert links(configured_page) == []


def test_a_repeated_skill_shares_one_issue(configured_page, github):
    # The LLM can plan a skill twice: the page must still render (unique widget keys), with one issue per skill
    repeated = LearningPlan(summary="Three steps.", steps=[step("javascript"), step("git"), step(" Git ")])
    configured_page.session_state["learning_plan"] = repeated
    configured_page.run()
    assert not configured_page.exception, configured_page.exception
    assert len(create_buttons(configured_page)) == 2
    assert "Same skill as step 2: its GitHub issue covers this step too." in [
        c.value for c in configured_page.caption
    ]
    assert github.requests == []


def test_page_finds_the_issue_of_a_regenerated_translated_plan(configured_page, github, tmp_path):
    preview(configured_page)
    click(configured_page, "Confirm & create")
    assert len(github.posts) == 1

    # New session, plan regenerated in French: the LLM writes "JavaScript (javascript)", other text
    other = open_page(tmp_path)
    other.session_state["learning_plan"] = LearningPlan(summary="Plan en français.", steps=[PlanStep(
        skill="JavaScript (javascript)", why="Toutes les équipes web l'utilisent.", action="Créer une app.",
        deliverables=["app"], duration_weeks=4, evidence_ad_ids=[918],
    )])
    other.run()
    preview(other)  # same key: the ESCO name from the gap, not the translated step name
    click(other, "Confirm & create")
    assert len(github.posts) == 1
    assert any("Already exists" in i.value for i in other.info)


# --- Chat: the agent drafts, the user confirms ---

def plan_context() -> IssueContext:
    return IssueContext(
        target_role=ROLE, occupation=OCCUPATION, steps=tuple(PLAN.steps), gap_skills=("javascript", "git")
    )


def propose(skill: str, answer: str = "Please check the preview below and confirm it.") -> list[AIMessage]:
    """One coach turn: propose_github_issue, then the answer."""
    call = {"name": "propose_github_issue", "args": {"skill": skill}, "id": f"call_{skill}"}
    return [AIMessage(content="", tool_calls=[call]), AIMessage(content=answer)]


def test_propose_tool_only_drafts(github):
    token = agent._issue_context.set(plan_context())
    try:
        from_plan = agent.propose_github_issue.invoke({"skill": "JavaScript"})
        without_step = agent.propose_github_issue.invoke({"skill": "docker"})
    finally:
        agent._issue_context.reset(token)
    # Same title and body as the plan page for this step; the ESCO name from the gap is the key's skill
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


@pytest.fixture
def chat(tmp_path, monkeypatch) -> AppTest:
    """Chat page of a guest with the plan of the plan page; the fake coach proposes an issue in each turn."""
    monkeypatch.setattr(config, "USERS_DB", tmp_path / "users.db")
    model = FakeChatModel(messages=iter([*propose("javascript"), *propose("javascript", "Again: check the preview.")]))
    monkeypatch.setattr(agent, "get_llm", lambda model_id=None: model)
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["user_api_key"] = "test-key"  # the app needs a key; the fake model never uses it
    at.session_state["cv_text"] = "Python"
    at.session_state["target_role"] = ROLE
    at.run()
    at.session_state["analysis"] = analysis()
    at.session_state["learning_plan"] = PLAN.model_copy(deep=True)
    at.switch_page("ui/chat.py").run()
    assert not at.exception, at.exception
    return at


def ask(at: AppTest, question: str = "Create a GitHub issue for javascript") -> None:
    at.chat_input[0].set_value(question).run()
    assert not at.exception, at.exception


def proposals(at: AppTest) -> list[dict]:
    return [p for m in at.session_state["messages"] for p in m.get("issue_proposals", [])]


def confirm_buttons(at: AppTest) -> list:
    return [b for b in at.button if b.label == "Confirm & create"]


def test_chat_shows_the_draft_without_an_api_call(github, chat):
    ask(chat)
    [proposal] = proposals(chat)
    assert proposal["key"] == KEY  # same key as the plan page issue of this step
    assert chat.text_input(key=f"chat_gh_title_{proposal['id']}").value == "Learn: javascript"
    assert "## Evidence\nad 918" in chat.text_area(key=f"chat_gh_body_{proposal['id']}").value
    assert github.requests == []

    # The form survives reruns and the next turn (the draft is part of the answer in the history)
    chat.run()
    ask(chat, "And again?")
    assert len(confirm_buttons(chat)) == 2 and github.requests == []


def test_chat_confirm_creates_exactly_one_issue(github, chat):
    ask(chat)
    [proposal] = proposals(chat)
    chat.text_input(key=f"chat_gh_title_{proposal['id']}").set_value("Learn JavaScript basics")
    click(chat, "Confirm & create")

    [post] = github.posts
    assert json.loads(post.content)["title"] == "Learn JavaScript basics"  # the corrected title
    url = f"https://github.com/{REPO}/issues/1"
    assert any(url in s.value and "created" in s.value for s in chat.success)
    assert confirm_buttons(chat) == []

    chat.run()  # later reruns: still one issue, the link stays
    assert len(github.posts) == 1 and any(url in s.value for s in chat.success)


def test_chat_double_confirm_gives_one_issue(github, chat):
    ask(chat)
    [proposal] = proposals(chat)
    # The first confirm is still running (guard set by its callback); the second click must not start another
    chat.session_state["chat_issue_pending"] = {KEY: {"id": proposal["id"], "started": time.time()}}
    click(chat, "Confirm & create")
    assert len(github.posts) == 1

    # A second draft of the same skill (next turn) finds the issue instead of creating another
    ask(chat, "Create it again")
    click(chat, "Confirm & create")
    assert len(github.posts) == 1
    assert any("Already exists" in i.value and f"{REPO}/issues/1" in i.value for i in chat.info)


def test_chat_finds_the_issue_of_the_plan_page(github, chat, tmp_path):
    plan_page = open_page(tmp_path)
    preview(plan_page)
    click(plan_page, "Confirm & create")
    assert len(github.posts) == 1

    ask(chat)
    click(chat, "Confirm & create")
    assert len(github.posts) == 1
    assert any("Already exists" in i.value and f"{REPO}/issues/1" in i.value for i in chat.info)


def test_chat_missing_token_drafts_but_disables_confirm(chat, monkeypatch):
    monkeypatch.setattr(config, "GITHUB_TOKEN", None)
    ask(chat)
    assert len(proposals(chat)) == 1  # the tool still drafts
    [button] = confirm_buttons(chat)
    assert button.disabled
    assert any("GitHub issues are off" in i.value for i in chat.info)
