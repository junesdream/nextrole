"""GitHub issues from learning plan steps (GitHub REST API via httpx), never twice for the same step.

Every issue NextRole creates has the label "nextrole" and a hidden marker <!-- nextrole-key: KEY --> in its
body. KEY = idempotency_key(user, target role, skill). Before creating, the existing "nextrole" issues are searched
for the marker, so a double click, a second session or a retry after a timeout finds the issue instead of
creating a duplicate.

Settings: config.GITHUB_TOKEN (fine-grained token with "Issues: read and write" on the repo) and
config.GITHUB_REPO ("owner/name"), both from .env. The token is only sent as a header, never logged.
"""
import hashlib
import re
import threading
from collections.abc import Iterable
from dataclasses import dataclass
from time import perf_counter

import httpx
from pydantic import BaseModel

from nextrole import config
from nextrole.monitoring import log_event
from nextrole.resilience import call_tool, is_tool_error
from nextrole.tools.learning_plan import PlanStep, evidence_text, step_deliverables

TOOL = "create_github_issue"  # name for resilience.call_tool, events and the failure simulator
LABEL = "nextrole"
MARKER = "<!-- nextrole-key: {key} -->"
KEY_CHARS = 16  # hex chars of the sha256 hash
MAX_PAGES = 10  # pages of 100 "nextrole" issues searched for the marker
_REPO = re.compile(r"[\w.-]+/[\w.-]+")
# Step name in a translated full plan: "Translated name (ESCO name)"
_ESCO_IN_BRACKETS = re.compile(r"\(([^()]+)\)\s*$")

TRANSPORT: httpx.BaseTransport | None = None  # tests: httpx.MockTransport (no real API calls)

# One create at a time per key, in all sessions of this process: a retry after a timeout waits for the
# first attempt (still running in its thread) and then finds its issue instead of creating a second one
_locks_guard = threading.Lock()
_key_locks: dict[str, threading.Lock] = {}


class GitHubIssue(BaseModel):
    number: int
    url: str      # html_url, for the "Open issue" link
    title: str
    created: bool  # False: the issue already existed (found by its key)


class IssueDraft(BaseModel):
    """Issue proposed in the chat; nothing is sent before the user confirms it."""

    skill: str  # ESCO name if the skill is in the gap: part of the idempotency key
    title: str
    body: str


@dataclass(frozen=True)
class IssueContext:
    """What a chat draft can use: the target role and, if there is one, the current learning plan."""

    target_role: str
    occupation: str | None = None
    steps: tuple[PlanStep, ...] = ()
    gap_skills: tuple[str, ...] = ()  # missing + optional missing skills of the analysis the plan was made for


class GitHubConfigError(ValueError):
    """Token, permissions, repo or issue content: trying again gives the same error (not retryable)."""


class GitHubUnavailableError(RuntimeError):
    """Timeout, connection error, rate limit or GitHub server error: a retry can work."""


def is_configured() -> bool:
    return bool(config.GITHUB_TOKEN and config.GITHUB_REPO)


def _normalize(text: str) -> str:
    return text.strip().lower()


def idempotency_key(user: str, target_role: str, skill: str) -> str:
    """Short sha256 over user, target role and skill (role and skill stripped + lowercased).

    Nothing from the plan: no plan text, plan cache key or other LLM output. A regenerated plan (other
    language, model, focus or wording) with the same skill for the same user and role finds the same issue.
    """
    text = "\x1f".join([user, _normalize(target_role), _normalize(skill)])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:KEY_CHARS]


def esco_skill(name: str, gap_skills: Iterable[str]) -> str:
    """ESCO name of a skill from the skill gap (data, not the LLM's wording).

    Matches the whole name or, in a translated full plan, the ESCO name in brackets
    ("Feuilles de style (CSS)" -> "css"); the name itself for a skill that is not in the gap.
    """
    gap = {_normalize(s): s for s in gap_skills}
    names = [name]
    if match := _ESCO_IN_BRACKETS.search(name):
        names.append(match.group(1))
    return next((gap[_normalize(n)] for n in names if _normalize(n) in gap), name)


def find_step(skill: str, context: IssueContext) -> PlanStep | None:
    """First plan step for this skill (same ESCO name or same step name), or None."""
    wanted = _normalize(esco_skill(skill, context.gap_skills))
    return next((s for s in context.steps if _normalize(esco_skill(s.skill, context.gap_skills)) == wanted), None)


def issue_title(step: PlanStep) -> str:
    return f"Learn: {step.skill}"


def issue_body(step: PlanStep, target_role: str, occupation: str) -> str:
    """Markdown body for the preview: why, action, deliverables as a checklist, evidence."""
    deliverables = step_deliverables(step) or [step.action]
    lines = [
        (f"**Target role:** {target_role} · **Occupation:** {occupation} · "
        f"**Estimate:** {step.duration_weeks} {'week' if step.duration_weeks == 1 else 'weeks'}"),
        "",
        "## Why",
        step.why,
        "",
        "## Action",
        step.action,
        "",
        "## Deliverables",
        *(f"- [ ] {item}" for item in deliverables),
        "",
        "## Evidence",
        evidence_text(step),
        "",
        "_Created with NextRole from a learning plan step._",
    ]
    return "\n".join(lines)


def skill_body(skill: str, target_role: str) -> str:
    """Short Markdown body for a skill without a learning plan step."""
    lines = [
        *([f"**Target role:** {target_role}", ""] if target_role else []),
        "## Goal",
        f"Learn {skill} and show it in a small project.",
        "",
        "## Deliverables",
        f"- [ ] Small project that uses {skill}",
        "- [ ] Short notes on what you learned",
        "",
        "_Drafted with NextRole in the chat (no learning plan step for this skill)._",
    ]
    return "\n".join(lines)


def draft_issue(skill: str, context: IssueContext) -> IssueDraft:
    """Draft for the chat, no API call: title and body of the matching plan step (as on the plan page),
    else a short draft from the skill."""
    if not skill.strip():
        raise ValueError("No skill given for the issue.")
    step = find_step(skill, context)
    if step is None:
        name = skill.strip()
        return IssueDraft(
            skill=esco_skill(name, context.gap_skills),
            title=f"Learn: {name}",
            body=skill_body(name, context.target_role),
        )
    return IssueDraft(
        skill=esco_skill(step.skill, context.gap_skills),
        title=issue_title(step),
        body=issue_body(step, context.target_role, context.occupation or ""),
    )


def error_message(error: dict) -> str:
    """User message of a resilience.tool_error result (without the exception class name)."""
    reason = error.get("reason", "")
    if "(timeout)" in reason:
        return f"GitHub did not answer in time ({reason}). Retrying is safe: an issue is never created twice."
    return reason.partition(": ")[2] or reason


# --- HTTP ---

def _client() -> httpx.Client:
    token, repo = config.GITHUB_TOKEN, config.GITHUB_REPO
    if not token or not repo:
        raise GitHubConfigError("GitHub is not configured: set GITHUB_TOKEN and GITHUB_REPO in .env.")
    if not _REPO.fullmatch(repo):
        raise GitHubConfigError(f"GITHUB_REPO must look like 'owner/name', not {repo!r}.")
    return httpx.Client(
        base_url=config.GITHUB_API_URL,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=config.GITHUB_TIMEOUT_S,
        transport=TRANSPORT,
    )


def _status_error(response: httpx.Response) -> Exception:
    """Clear message per status code; only GitHub's short "message" field is shown, never request data."""
    try:
        detail = str(response.json().get("message", ""))
    except ValueError:
        detail = ""
    repo, code = config.GITHUB_REPO, response.status_code
    rate_limited = code == 429 or (
        code == 403 and (response.headers.get("x-ratelimit-remaining") == "0" or "rate limit" in detail.lower())
    )
    if rate_limited:
        return GitHubUnavailableError(f"GitHub rate limit reached ({code}). Please try again in a few minutes.")
    if code == 401:
        return GitHubConfigError("GitHub rejected the token (401). Check GITHUB_TOKEN in .env (expired or wrong?).")
    if code == 403:
        return GitHubConfigError(
            f"The token may not create issues in {repo} (403). It needs the permission 'Issues: read and write'."
        )
    if code == 404:
        return GitHubConfigError(
            f"Repository {repo} not found, or the token cannot see it (404). Check GITHUB_REPO (owner/name)."
        )
    if code == 422:
        return GitHubConfigError(f"GitHub rejected the issue (422): {detail or 'validation failed'}.")
    if code >= 500:
        return GitHubUnavailableError(f"GitHub is not available right now ({code}). Please try again later.")
    return GitHubConfigError(f"GitHub request failed ({code}): {detail or response.reason_phrase}.")


def _request(client: httpx.Client, method: str, path: str, **kwargs) -> httpx.Response:
    try:
        response = client.request(method, path, **kwargs)
    except httpx.TimeoutException as e:
        raise GitHubUnavailableError(f"GitHub did not answer within {config.GITHUB_TIMEOUT_S} s.") from e
    except httpx.RequestError as e:
        raise GitHubUnavailableError(f"Could not reach GitHub ({type(e).__name__}).") from e
    if not response.is_success:
        raise _status_error(response)
    return response


def _issue(data: dict, created: bool) -> GitHubIssue:
    return GitHubIssue(number=data["number"], url=data["html_url"], title=data["title"], created=created)


def _find(client: httpx.Client, key: str) -> GitHubIssue | None:
    marker = MARKER.format(key=key)
    for page in range(1, MAX_PAGES + 1):
        issues = _request(client, "GET", f"/repos/{config.GITHUB_REPO}/issues", params={
            "labels": LABEL, "state": "all", "per_page": 100, "page": page,
        }).json()
        match = next((i for i in issues if marker in (i.get("body") or "")), None)
        if match is not None:
            return _issue(match, created=False)
        if len(issues) < 100:
            return None
    return None


def _lock_for(key: str) -> threading.Lock:
    with _locks_guard:
        return _key_locks.setdefault(key, threading.Lock())


# --- Public API ---

def find_issue_by_key(key: str) -> GitHubIssue | None:
    """The "nextrole" issue (open or closed) whose body has the marker of this key, or None. Raises on errors."""
    with _client() as client:
        return _find(client, key)


def create_issue(title: str, body: str, key: str) -> GitHubIssue:
    """Create the issue, or return the existing one for this key (created=False). Raises on errors."""
    with _lock_for(key), _client() as client:
        existing = _find(client, key)
        if existing is not None:
            return existing
        response = _request(client, "POST", f"/repos/{config.GITHUB_REPO}/issues", json={
            "title": title,
            "body": f"{body.rstrip()}\n\n{MARKER.format(key=key)}",
            "labels": [LABEL],
        })
        return _issue(response.json(), created=True)


def create_issue_safely(title: str, body: str, key: str) -> GitHubIssue | dict:
    """create_issue via resilience.call_tool: timeout, structured error instead of an exception. Never raises.

    Logs a github_issue event (outcome created / exists / error); never the token, title or body.
    """
    start = perf_counter()
    result = call_tool(TOOL, create_issue, title, body, key)
    seconds = round(perf_counter() - start, 3)
    if is_tool_error(result):
        log_event("github_issue", step=TOOL, tool=TOOL, outcome="error", retryable=result["retryable"],
                  duration_s=seconds)
    else:
        log_event("github_issue", step=TOOL, tool=TOOL, outcome="created" if result.created else "exists",
                  duration_s=seconds)
    return result
