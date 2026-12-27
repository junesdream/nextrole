"""Live updates: fetch live ads from Arbeitnow, schedule updates, run history and digest.

The schedule and history are shared by all users. Their target role can come from a user's profile, so
without a login the status is shown without roles, digests and error texts, and the schedule cannot be
changed. A manual run embeds new ads (API cost), so it needs a login and uses the per-user limits;
it uses the user's own OpenRouter key if one is sent. Scheduled runs (the worker) always use the
server's key, so a schedule can only be saved if the server has one.
"""
import threading
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nextrole import config, profiles, sessions
from nextrole.api.auth import get_optional_user
from nextrole.api.limits import Ai, CurrentUser, limit_user
from nextrole.api.progress import Emit, stream, wants_stream
from nextrole.guard import check_user_input
from nextrole.pipeline import scheduler
from nextrole.pipeline.scheduler import RunRecord, Schedule
from nextrole.runtime import has_api_key

router = APIRouter(prefix="/live-updates", tags=["live updates"])

WORKER_COMMAND = "uv run python -m nextrole.pipeline.scheduler"
BUSY = "An update is already running. Please wait."
# One manual run at a time in this process: parallel runs would embed the same ads twice
_run_lock = threading.Lock()


class LiveStatus(BaseModel):
    schedule: Schedule
    intervals: dict[int, str]  # minutes -> label
    runs: list[RunRecord]  # newest first
    next_run: datetime | None  # None: paused
    due_now: bool
    worker_seen_s: float | None  # None: never ran
    worker_running: bool
    worker_command: str
    collection: str
    max_pages: int


def _status() -> LiveStatus:
    now = datetime.now().astimezone()
    schedule = scheduler.load_schedule()
    history = scheduler.load_history()
    planned = scheduler.next_run(schedule, history, now)
    seen = scheduler.worker_seen(history, now)
    return LiveStatus(
        schedule=schedule,
        intervals=config.SCHEDULE_INTERVALS,
        runs=history.runs[::-1],
        next_run=planned,
        due_now=planned is not None and planned <= now,
        worker_seen_s=seen,
        worker_running=seen is not None and seen <= config.WORKER_ALIVE_S,
        worker_command=WORKER_COMMAND,
        collection=config.COLLECTION_LIVE,
        max_pages=config.LIVE_MAX_PAGES,
    )


def _public(status: LiveStatus) -> LiveStatus:
    """Without anything that can come from a user: roles, digests and error texts (they can quote the role)."""
    runs = [
        run.model_copy(update={"target_role": "", "digest": [], "errors": ["Log in to see details."] if run.errors else []})
        for run in status.runs
    ]
    schedule = status.schedule.model_copy(update={"target_role": ""})
    return status.model_copy(update={"schedule": schedule, "runs": runs})


@router.get("")
def get_status(user: Annotated[sessions.SessionUser | None, Depends(get_optional_user)]) -> LiveStatus:
    return _status() if user else _public(_status())


@router.put("/schedule")
def save_schedule(body: Schedule, user: CurrentUser) -> LiveStatus:
    if not has_api_key():  # no user key in this context: the server's key
        raise HTTPException(503, "No OpenRouter API key is configured on the server.")
    if body.interval_minutes not in config.SCHEDULE_INTERVALS:
        raise HTTPException(400, "Unsupported interval.")
    role = body.target_role.strip()
    if role:
        guard = check_user_input(role)
        if not guard.ok:
            raise HTTPException(400, guard.reason)
    scheduler.save_schedule(body.model_copy(update={"target_role": role}))
    return _status()


@router.delete("/schedule")
def cancel_schedule(user: CurrentUser) -> LiveStatus:
    """Turn scheduled updates off and clear interval and target role."""
    scheduler.save_schedule(Schedule())
    return _status()


def _run(user_id: int, emit: Emit | None = None) -> RunRecord:
    if not _run_lock.acquire(blocking=False):
        raise HTTPException(409, BUSY)
    try:
        schedule = scheduler.load_schedule()
        # Digest for the scheduled role, else the profile's target role
        role = schedule.target_role or profiles.get_profile(user_id).target_role
        on_progress = (lambda fraction, text: emit("progress", {"fraction": fraction, "text": text})) if emit else None
        return scheduler.run_job(schedule.model_copy(update={"target_role": role}), "manual", on_progress=on_progress)
    finally:
        _run_lock.release()


@router.post("/run")
async def run_now(request: Request, user: CurrentUser, ai: Ai) -> RunRecord:
    if _run_lock.locked():
        raise HTTPException(409, BUSY)  # does not count for the limits
    await limit_user(user, ai)
    if wants_stream(request):
        return stream(lambda emit: _run(user.id, emit))
    return await run_in_threadpool(_run, user.id)
