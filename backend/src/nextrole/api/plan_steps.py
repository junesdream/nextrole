"""Actions on one plan step: Context7 learning resources and a GitHub issue."""
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from nextrole import config, learning_plans
from nextrole.api.limits import CurrentUser
from nextrole.api.plan_view import PlanView, build_view, issue_key, plan_id
from nextrole.api.profile import Tracker
from nextrole.integrations import github_issues
from nextrole.integrations.context7 import fetch_snippet, find_resources, library_labels
from nextrole.learning_plans import Record, analysis_for
from nextrole.monitoring import log_event
from nextrole.resilience import is_tool_error
from nextrole.text_utils import shorten_preview
from nextrole.tools.learning_plan import PlanStep, add_resource

router = APIRouter(prefix="/learning-plan/steps/{number}", tags=["learning plan"])


class Library(BaseModel):
    library_id: str
    title: str
    label: str
    url: str


class Proposal(BaseModel):
    status: Literal["found", "not_found", "not_applicable", "error"]
    message: str | None
    library_name: str | None
    libraries: list[Library]


class PlanRef(BaseModel):
    plan_id: str


class Resource(PlanRef):
    library_id: str
    title: Annotated[str, Field(max_length=200)] = ""


class Issue(PlanRef):
    title: Annotated[str, Field(max_length=256)] = ""
    body: Annotated[str, Field(max_length=65536)]  # GitHub's limit


class Snippet(BaseModel):
    snippet: str | None
    error: str | None


def _step(user_id: int, number: int, shown: str) -> tuple[Record, PlanStep]:
    """The step of the shown plan; 409 if the page is outdated."""
    record = learning_plans.load(user_id)
    if record is None or record.plan is None or plan_id(record.current) != shown:
        raise HTTPException(409, "The plan has changed. Please reload the page.")
    if not 1 <= number <= len(record.plan.steps):
        raise HTTPException(404, "No such step.")
    return record, record.plan.steps[number - 1]


@router.post("/resources/search")
def search_resources(number: int, body: PlanRef, user: CurrentUser, tracker: Tracker) -> Proposal:
    """Mapping the skill to a library is an LLM call, so it is limited and its cost recorded."""
    _, step = _step(user.id, number, body.plan_id)
    proposal = find_resources(step.skill, run_config={"callbacks": [tracker]})
    with learning_plans.user_lock(user.id):
        record, _ = _step(user.id, number, body.plan_id)
        record.proposals[f"{body.plan_id}:{number}"] = proposal
        learning_plans.save(user.id, record)
    labels = library_labels(proposal.candidates)
    message = proposal.message
    if proposal.status == "error":
        # The details are in the server log; they can contain provider messages
        message = "Could not load resources. Please try again."
    return Proposal(
        status=proposal.status,
        message=message,
        library_name=proposal.library_name,
        libraries=[
            Library(library_id=c.library_id, title=c.title, label=labels[c.library_id].replace("`", ""), url=c.url)
            for c in proposal.candidates
        ],
    )


def _candidate(record: Record, key: str, library_id: str):
    """Only a library Context7 proposed for this step, so no other URL gets into the plan."""
    proposal = record.proposals.get(key)
    found = next((c for c in proposal.candidates if c.library_id == library_id), None) if proposal else None
    if found is None:
        raise HTTPException(404, "Search for resources first.")
    return found


@router.get("/resources/snippet")
def resource_snippet(number: int, plan_id: str, library_id: str, user: CurrentUser) -> Snippet:
    record, step = _step(user.id, number, plan_id)
    docs = fetch_snippet(_candidate(record, f"{plan_id}:{number}", library_id), step.skill)
    if docs.error:
        return Snippet(snippet=None, error="Could not load the docs excerpt.")
    text = shorten_preview(docs.snippet, config.CONTEXT7_SNIPPET_CHARS - 1)[0] if docs.snippet else None
    return Snippet(snippet=text, error=None)


@router.post("/resources")
def save_resource(number: int, body: Resource, user: CurrentUser) -> PlanView:
    with learning_plans.user_lock(user.id):
        record, step = _step(user.id, number, body.plan_id)
        key = f"{body.plan_id}:{number}"
        chosen = _candidate(record, key, body.library_id)
        resource = {"title": body.title.strip() or chosen.title, "url": chosen.url, "library": chosen.title}
        if not add_resource(step, resource):
            raise HTTPException(409, "This resource is already in the plan.")
        record.proposals.pop(key, None)
        learning_plans.save(user.id, record)
    return build_view(user.id, record, user.target_role)


@router.post("/issue")
def create_issue(number: int, body: Issue, user: CurrentUser) -> PlanView:
    """Called after the user confirmed the preview. Never creates the same issue twice."""
    if not github_issues.is_configured():
        raise HTTPException(400, "GitHub issues are off on this server.")
    record, step = _step(user.id, number, body.plan_id)
    made_for = analysis_for(record.progress.result(), record.current.occupation)
    key = issue_key(user.id, step, made_for)
    title = body.title.strip() or github_issues.issue_title(step)
    result = github_issues.create_issue_safely(title, body.body, key)
    if is_tool_error(result):
        log_event("error", step=github_issues.TOOL, error="issue_not_created")
        raise HTTPException(502, f"Could not create the issue: {github_issues.error_message(result)}")
    with learning_plans.user_lock(user.id):
        record = learning_plans.load(user.id)
        if record is None:
            raise HTTPException(409, "The plan has changed. Please reload the page.")
        record.issues[key] = result
        learning_plans.save(user.id, record)
    return build_view(user.id, record, user.target_role)
