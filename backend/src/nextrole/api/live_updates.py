"""Live updates: fetch live ads from Arbeitnow, schedule updates, run history and digest.

Access as in the Streamlit page (ui/updates.py): status and schedule are open to guests, and the schedule
and history are shared by everyone. A manual run embeds new ads (API cost), so it needs a login and uses
the per-user limits.
"""
import threading
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nextrole import config, profiles
from nextrole.api.knowledge import require_api_key
from nextrole.api.limits import CurrentUser, limit_user
from nextrole.guard import check_user_input
from nextrole.pipeline import scheduler
from nextrole.pipeline.scheduler import RunRecord, Schedule

router = APIRouter(prefix="/live-updates", tags=["live updates"], dependencies=[Depends(require_api_key)])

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


@router.get("")
def get_status() -> LiveStatus:
    return _status()


@router.put("/schedule")
def save_schedule(body: Schedule) -> LiveStatus:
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
def cancel_schedule() -> LiveStatus:
    """Turn scheduled updates off and clear interval and target role."""
    scheduler.save_schedule(Schedule())
    return _status()


def _run(user_id: int) -> RunRecord:
    if not _run_lock.acquire(blocking=False):
        raise HTTPException(409, BUSY)
    try:
        schedule = scheduler.load_schedule()
        # Digest for the scheduled role, else the profile's target role
        role = schedule.target_role or profiles.get_profile(user_id).target_role
        return scheduler.run_job(schedule.model_copy(update={"target_role": role}), "manual")
    finally:
        _run_lock.release()


@router.post("/run")
async def run_now(user: CurrentUser) -> RunRecord:
    if _run_lock.locked():
        raise HTTPException(409, BUSY)  # does not count for the limits
    await limit_user(user)
    return await run_in_threadpool(_run, user.id)
