"""Scheduled live updates with a digest for the target role.

Run the worker: uv run python -m nextrole.pipeline.scheduler   (stop with Ctrl+C)

- The UI (Live updates page) writes data/schedule.json: {enabled, interval_minutes, target_role}.
- The worker checks every SCHEDULER_TICK_S seconds; when enabled and due, it runs live_update and a digest
  (new live ads since the last run that match target_role), and appends the run to
  data/schedule_history.json. It also writes its heartbeat there, so the UI can show if it is running.
- A failed run is recorded with status "error"; the next run follows at the next interval.
"""
import json
import logging
import os
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ValidationError

from nextrole import config
from nextrole.monitoring import setup_logging
from nextrole.pipeline import live_update
from nextrole.pipeline.live_update import RunResult, now_iso
from nextrole.rag import retriever
from nextrole.runtime import redact

logger = logging.getLogger("nextrole")


class Schedule(BaseModel):
    enabled: bool = False
    interval_minutes: int = 60
    target_role: str = ""


class DigestItem(BaseModel):
    title: str
    url: str
    company: str
    esco_label: str
    distance: float  # vector distance to the target role (smaller = better)


class RunRecord(BaseModel):
    time: str      # start, ISO with offset
    finished: str
    trigger: Literal["schedule", "manual"]
    status: Literal["ok", "partial", "error"]  # partial: errors, but some ads were fetched
    target_role: str
    fetched: int
    it_jobs: int
    new: int
    updated: int
    unchanged: int = 0   # default: runs saved before this field existed
    duplicates: int = 0
    errors: list[str]
    digest: list[DigestItem]


class History(BaseModel):
    heartbeat: str | None = None  # last time the worker checked the schedule
    runs: list[RunRecord] = []    # oldest first


# --- Files ---

def _read(path: Path, model: type[BaseModel]):
    """Model from a JSON file; defaults if the file is missing or broken (logged)."""
    if not path.exists():
        return model()
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValidationError, ValueError) as e:
        logger.warning("cannot read %s (%s), using defaults", path, e, extra={"step": "scheduler"})
        return model()


def _write(path: Path, model: BaseModel) -> None:
    """Atomic write: the other process never reads a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(model.model_dump(), ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def load_schedule(path: Path | None = None) -> Schedule:
    return _read(path or config.SCHEDULE_FILE, Schedule)


def save_schedule(schedule: Schedule, path: Path | None = None) -> None:
    _write(path or config.SCHEDULE_FILE, schedule)


def load_history(path: Path | None = None) -> History:
    return _read(path or config.SCHEDULE_HISTORY_FILE, History)


def append_run(record: RunRecord, path: Path | None = None) -> None:
    history = load_history(path)
    history.runs = [*history.runs, record][-config.SCHEDULE_HISTORY_MAX:]
    _write(path or config.SCHEDULE_HISTORY_FILE, history)


def write_heartbeat(now: datetime, path: Path | None = None) -> None:
    history = load_history(path)
    history.heartbeat = now.isoformat(timespec="seconds")
    _write(path or config.SCHEDULE_HISTORY_FILE, history)


# --- Timing ---

def last_run_time(history: History) -> datetime | None:
    return datetime.fromisoformat(history.runs[-1].time) if history.runs else None


def next_run(schedule: Schedule, history: History, now: datetime) -> datetime | None:
    """None if paused; now if there was no run yet."""
    if not schedule.enabled:
        return None
    last = last_run_time(history)
    return now if last is None else last + timedelta(minutes=schedule.interval_minutes)


def is_due(schedule: Schedule, history: History, now: datetime) -> bool:
    planned = next_run(schedule, history, now)
    return planned is not None and now >= planned


def worker_seen(history: History, now: datetime) -> float | None:
    """Seconds since the worker's last heartbeat, or None if it never ran."""
    if not history.heartbeat:
        return None
    return (now - datetime.fromisoformat(history.heartbeat)).total_seconds()


# --- Run ---

def build_digest(target_role: str, since_ts: int) -> list[DigestItem]:
    """Live ads first seen after since_ts (unix) that match the target role (vector search)."""
    results = retriever.search(
        config.COLLECTION_LIVE, target_role, k=config.DIGEST_K, metadata_filter={"first_seen": {"$gt": since_ts}}
    )
    return [
        DigestItem(
            title=doc.metadata.get("title", ""),
            url=doc.metadata.get("url", ""),
            company=doc.metadata.get("company", ""),
            esco_label=doc.metadata.get("esco_label", ""),
            distance=float(distance),
        )
        for doc, distance in results
        if distance <= config.DIGEST_MAX_DISTANCE
    ]


def run_job(
    schedule: Schedule,
    trigger: Literal["schedule", "manual"],
    on_progress: Callable[[float, str], None] | None = None,
    history_path: Path | None = None,
) -> RunRecord:
    """Live update + digest; the run is always appended to the history, errors included."""
    previous = last_run_time(load_history(history_path))
    try:
        result = live_update.run(on_progress=on_progress)
    except Exception as e:  # noqa: BLE001 - run() records its own errors; this is a last safety net
        result = RunResult(started=now_iso(), finished=now_iso(), errors=[redact(f"{type(e).__name__}: {e}")])

    digest: list[DigestItem] = []
    role = schedule.target_role.strip()
    if role:
        try:
            # Ads first seen after the previous run started; first run: all ads
            digest = build_digest(role, int(previous.timestamp()) if previous else 0)
        except Exception as e:  # noqa: BLE001 - a failed digest is recorded; the run is still saved
            result.errors.append(redact(f"Digest: {type(e).__name__}: {e}"))

    status = "ok" if not result.errors else ("partial" if result.fetched else "error")
    record = RunRecord(
        time=result.started, finished=now_iso(), trigger=trigger, status=status, target_role=role,
        fetched=result.fetched, it_jobs=result.it_jobs, new=result.new, updated=result.updated,
        unchanged=result.unchanged, duplicates=result.duplicates, errors=result.errors, digest=digest,
    )
    append_run(record, history_path)
    logger.log(
        logging.INFO if status == "ok" else logging.WARNING,
        "trigger=%s status=%s new=%d updated=%d digest=%d role=%r",
        trigger, status, record.new, record.updated, len(digest), role,
        extra={"step": "scheduler"},
    )
    return record


def tick(now: datetime, schedule_path: Path | None = None, history_path: Path | None = None) -> RunRecord | None:
    """One worker check: heartbeat, then run if due. Returns the run, or None if not due."""
    write_heartbeat(now, history_path)
    schedule = load_schedule(schedule_path)
    if not is_due(schedule, load_history(history_path), now):
        return None
    return run_job(schedule, "schedule", history_path=history_path)


def main() -> None:
    setup_logging()
    logger.info("worker started, tick every %d s", config.SCHEDULER_TICK_S, extra={"step": "scheduler"})
    try:
        while True:
            try:
                tick(datetime.now().astimezone())
            except Exception:  # never crash the loop; next check at the next tick
                logger.exception("tick failed", extra={"step": "scheduler"})
            time.sleep(config.SCHEDULER_TICK_S)
    except KeyboardInterrupt:
        logger.info("worker stopped", extra={"step": "scheduler"})


if __name__ == "__main__":
    main()
