"""Learning plan of the logged-in user: show, create or focus it, and export it."""
from datetime import date
from functools import partial
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nextrole import config, learning_plans, profiles, user_limits
from nextrole.api.limits import Ai, CurrentUser, limit_user
from nextrole.api.plan_view import PlanView, build_view
from nextrole.api.progress import Emit, step, stream, wants_stream
from nextrole.export import plan_to_csv, plan_to_json, plan_to_pdf
from nextrole.learning_plans import PLAN_STEP, PlanChoice, Record, analysis_for
from nextrole.monitoring import log_event, logger, update_event_context
from nextrole.resilience import safe_traceback
from nextrole.tools.learning_plan import focus_key

router = APIRouter(prefix="/learning-plan", tags=["learning plan"])


class PlanRequest(BaseModel):
    language: str = "en"  # code, see config.SUPPORTED_LANGUAGES
    focus: list[str] = []  # missing skills to focus on; empty = full plan
    occupation: str | None = None  # focus skills of an occupation picked in the votes chart


def server_error(step: str, error: Exception) -> HTTPException:
    """Log type and stack (no messages: they can quote user data) and return a generic 500."""
    logger.error("request failed:\n%s", safe_traceback(error), extra={"step": step})
    log_event("error", step=step, error=type(error).__name__)
    return HTTPException(500, "Something went wrong on the server. Please try again.")


def _prepare(user_id: int, session_role: str, body: PlanRequest, model: str | None) -> tuple[Record, PlanChoice]:
    """All input checks, before the limits and any LLM call."""
    model = None if model == config.LLM_MODEL else model
    language = config.SUPPORTED_LANGUAGES.get(body.language)
    if language is None:
        raise HTTPException(400, "Unsupported language.")
    profile = profiles.get_profile(user_id, session_role)
    if not profile.target_role or not profile.skills:
        raise HTTPException(400, "Add a target role and skills on your profile first.")

    record = learning_plans.load(user_id)
    current = record is not None and record.matches(profile)
    focus = list(focus_key(body.focus))
    if not focus:
        choice = PlanChoice(language=language, model=model)
        return (record if current else learning_plans.new_record(profile)), choice

    if not current or not record.progress.complete:
        raise HTTPException(409, "Your profile changed. Create the full plan first.")
    analysis = record.progress.result()
    matched = analysis.occupation.occupation
    occupation = body.occupation if body.occupation != matched else None
    if occupation and occupation not in analysis.occupation.votes:
        raise HTTPException(400, "Unknown occupation.")
    try:
        made_for = analysis_for(analysis, occupation)
    except (ValueError, OSError) as e:
        raise server_error("compare_occupation", e) from None
    if not set(focus) <= set(made_for.gap.missing):
        raise HTTPException(400, "Select only skills from the missing list.")
    return record, PlanChoice(language=language, occupation=occupation, focus=focus, model=model)


def _build(
    user_id: int, session_role: str, body: PlanRequest, model: str | None,
    tracker: user_limits.UserUsageTracker | None,
    emit: Emit | None = None,
) -> PlanView:
    with learning_plans.user_lock(user_id):
        record, choice = _prepare(user_id, session_role, body, model)  # again: it may have changed while waiting
        if tracker is None and learning_plans.needs_llm(record, choice):
            raise HTTPException(409, "The plan changed in the meantime. Please try again.")
        update_event_context(language=choice.language)
        if record.progress.error or record.plan_error:
            log_event("retry", step=PLAN_STEP, trigger="user")
        try:
            run_config = {"callbacks": [tracker]} if tracker else None
            learning_plans.generate(record, choice, run_config, on_step=partial(step, emit))
            learning_plans.save(user_id, record)
            return build_view(user_id, record, session_role)
        except Exception as e:  # noqa: BLE001 - logged without personal data, generic answer
            raise server_error(PLAN_STEP, e) from None


@router.get("")
def get_plan(user: CurrentUser) -> PlanView | None:
    """The saved plan, or null. No LLM call."""
    record = learning_plans.load(user.id)
    if record is None:
        return None
    try:
        return build_view(user.id, record, user.target_role)
    except Exception as e:  # noqa: BLE001
        raise server_error("load_learning_plan", e) from None


@router.post("")
async def create_plan(body: PlanRequest, request: Request, user: CurrentUser, ai: Ai) -> PlanView:
    """Create (or retry, focus, reset) the plan. Only a request that needs the LLM counts for the limits."""
    record, choice = await run_in_threadpool(_prepare, user.id, user.target_role, body, ai.model)
    tracker = await limit_user(user, ai) if learning_plans.needs_llm(record, choice) else None
    args = (user.id, user.target_role, body, ai.model, tracker)
    if wants_stream(request):
        return stream(lambda emit: _build(*args, emit))
    return await run_in_threadpool(_build, *args)


@router.get("/export/{fmt}")
def export_plan(fmt: Literal["pdf", "csv", "json"], user: CurrentUser) -> Response:
    record = learning_plans.load(user.id)
    if record is None or record.plan is None:
        raise HTTPException(404, "There is no learning plan yet.")
    try:
        made_for = analysis_for(record.progress.result(), record.current.occupation)
        if fmt == "pdf":
            content, media_type = plan_to_pdf(record.plan, made_for), "application/pdf"
        elif fmt == "csv":
            content, media_type = plan_to_csv(record.plan, made_for.target_role), "text/csv"
        else:
            content, media_type = plan_to_json(record.plan, made_for), "application/json"
    except Exception as e:  # noqa: BLE001
        raise server_error("export_plan", e) from None
    name = f"nextrole-plan-{date.today().isoformat()}.{fmt}"
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})
