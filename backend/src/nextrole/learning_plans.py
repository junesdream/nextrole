"""Learning plan of a web user: what Streamlit keeps in the browser session, stored per user.

One record per user (table learning_plans, schema in users.py): the analysis (finished steps are kept,
so a retry starts at the failed step), the created plans, Context7 proposals and created GitHub issues.
"""
import json
import threading
from collections.abc import Callable
from contextlib import closing
from time import perf_counter

from langchain_core.runnables import RunnableConfig
from pydantic import BaseModel, ValidationError

from nextrole import users
from nextrole.analysis import (
    AnalysisProgress,
    AnalysisResult,
    compare_occupation,
    run_analysis_steps,
)
from nextrole.integrations.context7 import ResourceProposal
from nextrole.integrations.github_issues import GitHubIssue
from nextrole.monitoring import log_event
from nextrole.profiles import Profile
from nextrole.resilience import call_tool, is_refusal, is_tool_error
from nextrole.tools.cv_skills import ExtractedSkills
from nextrole.tools.learning_plan import LearningPlan, create_learning_plan

PLAN_STEP = "create_learning_plan"

_locks_guard = threading.Lock()
_user_locks: dict[int, threading.Lock] = {}


class PlanChoice(BaseModel):
    """Which plan: language, occupation (None = the matched one), focus skills (empty = full plan) and model."""

    language: str  # name, e.g. "Deutsch"
    occupation: str | None = None
    focus: list[str] = []
    model: str | None = None  # None = the default model

    @property
    def key(self) -> str:
        # The default model is left out, so plans saved before the model choice keep their key
        model = [self.model] if self.model else []
        return json.dumps([self.language, self.occupation, self.focus, *model], ensure_ascii=False)


class PlanError(BaseModel):
    """A failed plan call. The reason is not kept: it can quote user input."""

    retryable: bool
    refused: bool  # the AI provider refused the request
    choice: PlanChoice


class Record(BaseModel):
    skills: list[str]  # the profile skills the analysis was made with
    progress: AnalysisProgress
    plans: dict[str, LearningPlan] = {}  # PlanChoice.key -> plan
    current: PlanChoice | None = None  # the plan that is shown
    plan_error: PlanError | None = None
    proposals: dict[str, ResourceProposal] = {}  # "plan id:step number" -> Context7 candidates
    issues: dict[str, GitHubIssue] = {}  # idempotency key -> issue

    def matches(self, profile: Profile) -> bool:
        return self.progress.target_role == profile.target_role and self.skills == profile.skills

    @property
    def plan(self) -> LearningPlan | None:
        return self.plans.get(self.current.key) if self.current else None


def user_lock(user_id: int) -> threading.Lock:
    """Held while a record is read, changed and saved, so parallel requests do not overwrite each other."""
    with _locks_guard:
        return _user_locks.setdefault(user_id, threading.Lock())


def load(user_id: int) -> Record | None:
    with closing(users._connect()) as conn:
        row = conn.execute("SELECT record FROM learning_plans WHERE user_id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    try:
        return Record.model_validate_json(row["record"])
    except ValidationError:
        # Saved by an older version: the user creates a new plan. The error would quote the record
        log_event("error", step="load_learning_plan", error="ValidationError")
        return None


def save(user_id: int, record: Record) -> None:
    with closing(users._connect()) as conn, conn:
        conn.execute(
            """INSERT INTO learning_plans (user_id, record) VALUES (?, ?)
               ON CONFLICT (user_id) DO UPDATE SET record = excluded.record""",
            (user_id, record.model_dump_json()),
        )


def new_record(profile: Profile) -> Record:
    # The saved (user-edited) skills replace the CV extraction step, as on the skill gap page
    progress = AnalysisProgress(target_role=profile.target_role, extracted=ExtractedSkills(skills=profile.skills))
    return Record(skills=profile.skills, progress=progress)


def needs_llm(record: Record, choice: PlanChoice) -> bool:
    """False if the analysis and this plan are saved already: showing it costs nothing."""
    return not record.progress.complete or choice.key not in record.plans


def analysis_for(analysis: AnalysisResult, occupation: str | None) -> AnalysisResult:
    """The analysis a plan is made for: matched occupation, or one picked in the votes chart. No LLM call."""
    if not occupation or occupation == analysis.occupation.occupation:
        return analysis
    return compare_occupation(analysis, occupation)


def generate(
    record: Record,
    choice: PlanChoice,
    run_config: RunnableConfig | None,
    on_step: Callable[..., None] | None = None,
) -> None:
    """Run the missing analysis steps, then create the plan of choice (or take the saved one).

    A failed step leaves the record with the error; a plan that was shown before stays.
    on_step(name, state, seconds=None, saved=False): live progress; state is "running", "done" or "failed".
    """
    report = on_step or (lambda *args, **kwargs: None)
    record.plan_error = None
    # A focus plan is made from the finished analysis: only the plan step is shown, as in Streamlit
    if not choice.focus:
        for name, seconds in record.progress.step_durations.items():
            report(name, "done", seconds, saved=True)
    if not record.progress.complete:
        record.progress = run_analysis_steps(
            "", record.progress.target_role, record.progress,
            on_step=lambda name: report(name, "running"),
            on_step_done=lambda name, seconds: report(name, "done", seconds),
            run_config=run_config,
        )
        if record.progress.error:
            report(record.progress.error.step, "failed")
            return
    if choice.key in record.plans:
        report(PLAN_STEP, "done", saved=True)
    else:
        analysis = analysis_for(record.progress.result(), choice.occupation)
        report(PLAN_STEP, "running")
        start = perf_counter()
        plan = call_tool(
            PLAN_STEP, create_learning_plan, analysis, choice.language,
            run_config=run_config, focus_skills=tuple(choice.focus),
        )
        if is_tool_error(plan):
            report(PLAN_STEP, "failed")
            record.plan_error = PlanError(
                retryable=plan["retryable"], refused=is_refusal(plan["reason"]), choice=choice
            )
            return
        report(PLAN_STEP, "done", perf_counter() - start)
        record.plans[choice.key] = plan
    record.current = choice
