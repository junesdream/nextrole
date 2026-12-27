"""What the learning plan page shows, built from the stored record. No LLM calls."""
import hashlib
import re

from pydantic import BaseModel

from nextrole import config, profiles
from nextrole.analysis import AnalysisResult
from nextrole.api.skill_gap import OccupationGap, _comparisons, _occupation_gap
from nextrole.integrations import github_issues
from nextrole.learning_plans import PLAN_STEP, PlanChoice, Record, analysis_for
from nextrole.monitoring import user_hash
from nextrole.tools.job_search import JobHit
from nextrole.tools.learning_plan import (
    MAX_FOCUS_SKILLS,
    LearningPlan,
    PlanStep,
    evidence_text,
    focus_plan_skills,
    step_deliverables,
    unplanned_skills,
)
from nextrole.tools.skill_coverage import CoveredSkill

REFUSED = "The AI provider refused the request. The server's API access must be checked."
# Full plan in another language: "Translated name (ESCO name)"
_ESCO_IN_BRACKETS = re.compile(r"\(([^()]+)\)\s*$")


class RunStep(BaseModel):
    name: str
    status: str  # "done" | "failed" | "not run"
    seconds: float | None = None


class Failure(BaseModel):
    message: str
    retryable: bool
    focus: list[str] = []  # the failed plan request, for the retry
    occupation: str | None = None


class StepView(BaseModel):
    skill: str
    duration_weeks: int
    why: str
    action: str
    deliverables: list[str]
    evidence: str
    resources: list[dict]
    issue_title: str
    issue_body: str
    issue: github_issues.GitHubIssue | None = None
    same_issue_as: int | None = None  # number of an earlier step with the same skill


class Results(OccupationGap):
    """The gap against the matched occupation, plus the plan."""

    votes: dict[str, int]
    comparisons: list[OccupationGap]
    covered: list[CoveredSkill]
    sources: list[JobHit]
    score_label: str
    plan_id: str
    plan_occupation: str
    focus: list[str]
    planned_skills: list[str]  # focused plan only
    left_out: list[str]  # focused plan: selected skills without a step
    coverage_note: str | None  # full plan: missing skills without a step
    summary: str
    steps: list[StepView]


class PlanView(BaseModel):
    target_role: str
    language: str  # code of the shown (or last requested) plan
    profile_changed: bool
    run_steps: list[RunStep]
    error: Failure | None = None
    result: Results | None = None
    max_focus_skills: int = MAX_FOCUS_SKILLS
    github_configured: bool


def plan_id(choice: PlanChoice) -> str:
    """Short id of the shown plan, so an action from an outdated page is noticed."""
    return hashlib.sha256(choice.key.encode()).hexdigest()[:12]


def issue_key(user_id: int, step: PlanStep, made_for: AnalysisResult) -> str:
    """The same key as in Streamlit, so both apps find each other's issues."""
    skill = github_issues.esco_skill(step.skill, [*made_for.gap.missing, *made_for.gap.optional_missing])
    return github_issues.idempotency_key(user_hash(user_id), made_for.target_role, skill)


def _coverage_note(missing: list[str], plan: LearningPlan) -> str | None:
    """As coverage_caption of the Streamlit page (which cannot be imported without running the page)."""
    names = set()
    for step in plan.steps:
        names.add(step.skill.strip().casefold())
        if match := _ESCO_IN_BRACKETS.search(step.skill):
            names.add(match.group(1).strip().casefold())
    left_out = [s for s in missing if s.strip().casefold() not in names]
    if not left_out:
        return None
    return (
        f"This plan covers {len(missing) - len(left_out)} of {len(missing)} missing skills "
        f"(max. {MAX_FOCUS_SKILLS} steps). Not planned: {', '.join(left_out)}. "
        "Select them in the Missing list to plan them."
    )


def _steps(user_id: int, record: Record, made_for: AnalysisResult) -> list[StepView]:
    views: list[StepView] = []
    first: dict[str, int] = {}
    for number, step in enumerate(record.plan.steps, 1):
        key = issue_key(user_id, step, made_for)
        earlier = first.get(key)
        first.setdefault(key, number)
        views.append(StepView(
            skill=step.skill,
            duration_weeks=step.duration_weeks,
            why=step.why,
            action=step.action,
            deliverables=step_deliverables(step),
            evidence=evidence_text(step),
            resources=step.resources,
            issue_title=github_issues.issue_title(step),
            issue_body=github_issues.issue_body(step, made_for.target_role, made_for.occupation.occupation),
            issue=record.issues.get(key),
            same_issue_as=earlier,
        ))
    return views


def _results(user_id: int, record: Record) -> Results:
    analysis = record.progress.result()
    choice = record.current
    made_for = analysis_for(analysis, choice.occupation)
    planned = focus_plan_skills(made_for, choice.focus) if choice.focus else []
    return Results(
        **_occupation_gap(analysis).model_dump(),
        votes=analysis.occupation.votes,
        comparisons=_comparisons(analysis),
        covered=analysis.coverage.covered,
        sources=analysis.jobs.hits,
        score_label=config.SCORE_LABEL,
        plan_id=plan_id(choice),
        plan_occupation=made_for.occupation.occupation,
        focus=choice.focus,
        planned_skills=planned,
        left_out=unplanned_skills(record.plan, planned),
        coverage_note=None if choice.focus else _coverage_note(made_for.gap.missing, record.plan),
        summary=record.plan.summary,
        steps=_steps(user_id, record, made_for),
    )


def _failure(record: Record) -> Failure | None:
    if error := record.progress.error:
        message = REFUSED if "PermissionDenied" in error.reason else f"The analysis failed at step {error.step}."
        return Failure(message=message, retryable=error.retryable)
    if error := record.plan_error:
        message = REFUSED if error.refused else "The learning plan could not be created."
        return Failure(
            message=message, retryable=error.retryable,
            focus=error.choice.focus, occupation=error.choice.occupation,
        )
    return None


def build_view(user_id: int, record: Record, session_role: str) -> PlanView:
    progress = record.progress
    rows = [
        RunStep(name=name, status=status, seconds=progress.step_durations.get(name))
        for name, status in progress.statuses()
    ]
    state = "done" if record.plan else "failed" if record.plan_error else "not run"
    rows.append(RunStep(name=PLAN_STEP, status=state))
    choice = record.current or (record.plan_error.choice if record.plan_error else None)
    codes = {name: code for code, name in config.SUPPORTED_LANGUAGES.items()}
    return PlanView(
        target_role=progress.target_role,
        language=codes.get(choice.language, "en") if choice else "en",
        profile_changed=not record.matches(profiles.get_profile(user_id, session_role)),
        run_steps=rows,
        error=_failure(record),
        result=_results(user_id, record) if record.plan else None,
        github_configured=github_issues.is_configured(),
    )
