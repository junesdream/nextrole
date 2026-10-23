"""Tests for the scheduler (live update and digest mocked; files in tmp_path)."""
import json
from datetime import UTC, datetime, timedelta

import pytest

from nextrole.pipeline import scheduler
from nextrole.pipeline.live_update import RunResult
from nextrole.pipeline.scheduler import DigestItem, History, RunRecord, Schedule

NOW = datetime(2026, 10, 23, 12, 0, tzinfo=UTC)


def record(started: datetime, status: str = "ok") -> RunRecord:
    return RunRecord(
        time=started.isoformat(), finished=started.isoformat(), trigger="schedule", status=status,
        target_role="", fetched=0, it_jobs=0, new=0, updated=0, errors=[], digest=[],
    )


@pytest.fixture
def paths(tmp_path):
    return tmp_path / "schedule.json", tmp_path / "schedule_history.json"


@pytest.fixture
def fake_run(monkeypatch):
    """live_update.run and build_digest without network; returns the digest calls."""
    calls = []

    def run(on_progress=None):
        return RunResult(started=NOW.isoformat(), finished=NOW.isoformat(), fetched=600, duplicates=66, it_jobs=200,
                         new=5, updated=1, unchanged=194, new_ids=["a"])

    def digest(role, since_ts):
        calls.append((role, since_ts))
        return [DigestItem(title="Backend Developer", url="https://www.arbeitnow.com/jobs/a", company="ACME",
                           esco_label="Software developers", distance=1.1)]

    monkeypatch.setattr(scheduler.live_update, "run", run)
    monkeypatch.setattr(scheduler, "build_digest", digest)
    return calls


# --- Due / not due / paused ---

def test_due_without_previous_run():
    assert scheduler.is_due(Schedule(enabled=True), History(), NOW)


def test_not_due_within_interval_and_due_after():
    history = History(runs=[record(NOW - timedelta(minutes=10))])
    schedule = Schedule(enabled=True, interval_minutes=15)
    assert not scheduler.is_due(schedule, history, NOW)
    assert scheduler.next_run(schedule, history, NOW) == NOW + timedelta(minutes=5)
    assert scheduler.is_due(schedule, history, NOW + timedelta(minutes=5))


def test_paused_is_never_due():
    schedule = Schedule(enabled=False, interval_minutes=15)
    assert not scheduler.is_due(schedule, History(), NOW)
    assert scheduler.next_run(schedule, History(runs=[record(NOW - timedelta(days=2))]), NOW) is None


def test_tick_not_due_writes_only_heartbeat(paths, fake_run):
    schedule_path, history_path = paths
    scheduler.save_schedule(Schedule(enabled=False), schedule_path)
    assert scheduler.tick(NOW, schedule_path, history_path) is None
    history = scheduler.load_history(history_path)
    assert history.runs == [] and history.heartbeat == NOW.isoformat()
    assert scheduler.worker_seen(history, NOW + timedelta(seconds=30)) == 30


# --- History ---

def test_due_tick_runs_and_appends_history(paths, fake_run):
    schedule_path, history_path = paths
    scheduler.save_schedule(Schedule(enabled=True, interval_minutes=60, target_role="Web developer"), schedule_path)

    first = scheduler.tick(NOW, schedule_path, history_path)
    assert first.status == "ok" and first.new == 5 and first.digest[0].url.endswith("/a")
    assert (first.unchanged, first.duplicates) == (194, 66)
    assert fake_run == [("Web developer", 0)]  # first run: all new ads

    # 30 min later: not due; 60 min later: due again, digest since the previous run
    assert scheduler.tick(NOW + timedelta(minutes=30), schedule_path, history_path) is None
    scheduler.tick(NOW + timedelta(minutes=60), schedule_path, history_path)
    runs = scheduler.load_history(history_path).runs
    assert len(runs) == 2
    assert fake_run[1] == ("Web developer", int(NOW.timestamp()))


def test_error_run_is_recorded_and_next_run_waits(paths, monkeypatch):
    schedule_path, history_path = paths
    schedule = Schedule(enabled=True, interval_minutes=15)
    scheduler.save_schedule(schedule, schedule_path)

    def broken(on_progress=None):
        raise RuntimeError("Chroma is locked")

    monkeypatch.setattr(scheduler.live_update, "run", broken)
    rec = scheduler.tick(NOW, schedule_path, history_path)  # must not raise
    assert rec.status == "error" and "Chroma is locked" in rec.errors[0]

    history = scheduler.load_history(history_path)
    assert [r.status for r in history.runs] == ["error"]
    # A failed run counts as a run: the next one follows at the next interval
    assert not scheduler.is_due(schedule, history, datetime.fromisoformat(rec.time) + timedelta(minutes=5))


def test_digest_error_makes_run_partial(paths, fake_run, monkeypatch):
    _, history_path = paths

    def broken_digest(role, since_ts):
        raise RuntimeError("embedding API down")

    monkeypatch.setattr(scheduler, "build_digest", broken_digest)
    rec = scheduler.run_job(Schedule(target_role="Data scientist"), "manual", history_path=history_path)
    assert rec.status == "partial" and rec.trigger == "manual"
    assert rec.errors == ["Digest: RuntimeError: embedding API down"]


def test_no_target_role_means_no_digest(paths, fake_run):
    _, history_path = paths
    rec = scheduler.run_job(Schedule(), "manual", history_path=history_path)
    assert rec.digest == [] and fake_run == []


def test_old_history_without_new_fields_still_loads(paths):
    _, history_path = paths
    old = record(NOW).model_dump(exclude={"unchanged", "duplicates"})
    history_path.write_text(json.dumps({"heartbeat": None, "runs": [old]}))
    assert scheduler.load_history(history_path).runs[0].unchanged == 0


def test_broken_files_fall_back_to_defaults(paths):
    schedule_path, history_path = paths
    schedule_path.write_text("{not json")
    history_path.write_text('{"runs": "nope"}')
    assert scheduler.load_schedule(schedule_path) == Schedule()
    assert scheduler.load_history(history_path) == History()
