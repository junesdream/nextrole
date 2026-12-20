"""Live updates page: fetch live IT ads from Arbeitnow, schedule updates, see run history and digest."""
import time
from datetime import datetime

import pandas as pd
import streamlit as st

from nextrole import config
from nextrole.guard import check_user_input
from nextrole.limits import check_request
from nextrole.pipeline import scheduler
from nextrole.pipeline.scheduler import RunRecord, Schedule

WORKER_COMMAND = "uv run python -m nextrole.pipeline.scheduler"
STATUS_ICONS = {"ok": "✅ ok", "partial": "⚠️ partial", "error": "❌ error"}


def fmt_time(value: str | datetime) -> str:
    dt = datetime.fromisoformat(value) if isinstance(value, str) else value
    return dt.strftime("%Y-%m-%d %H:%M")


def md_link(title: str, url: str) -> str:
    # Brackets in job titles would break the markdown link
    return f"[{title.replace('[', '(').replace(']', ')')}]({url})"


def show_counts(record: RunRecord) -> None:
    cols = st.columns(5)
    cols[0].metric("Fetched", record.fetched, help=f"API rows incl. {record.duplicates} duplicates (pages overlap)")
    cols[1].metric("IT ads", record.it_jobs, help="Unique ads that passed the IT filter = new + updated + unchanged")
    cols[2].metric("New", record.new)
    cols[3].metric("Updated", record.updated)
    cols[4].metric("Unchanged", record.unchanged, help="Already stored with the same text (not re-embedded)")
    if record.errors:
        show = st.error if record.status == "error" else st.warning
        show("Errors in this run:\n\n" + "\n".join(f"- {e}" for e in record.errors))
    else:
        st.success(
            f"Update finished: {record.new} new, {record.updated} updated, {record.unchanged} unchanged live ads."
        )


def show_digest(record: RunRecord) -> None:
    st.caption(
        f"Run {fmt_time(record.time)} · target role '{record.target_role}' · "
        "new live ads since the previous run that match the role"
    )
    if not record.digest:
        st.info("No new live ads matched the target role in this run.")
    for item in record.digest:
        st.markdown(f"- {md_link(item.title, item.url)} · {item.company} · {item.esco_label}")


st.title("Live updates")
st.markdown(
    "Live jobs from [Arbeitnow](https://www.arbeitnow.com) – current, real IT job ads (mostly Germany/EU). "
    f"They are stored in the separate collection `{config.COLLECTION_LIVE}`; "
    "the synthetic JobSet ads stay the main knowledge base."
)

now = datetime.now().astimezone()
schedule = scheduler.load_schedule()

# --- 1. Update now ---
st.header("Update now")
st.caption(
    f"Fetches up to {config.LIVE_MAX_PAGES} pages (300 ads each), keeps IT ads (title/tags), "
    "assigns an occupation by majority vote over the JobSet ads and saves new or changed ads."
)
if st.button("Update now", type="primary"):
    # New ads are embedded (API cost) -> same limits as other requests
    ok, reason = check_request(
        st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time()
    )
    if not ok:
        st.warning(reason)
    else:
        bar = st.progress(0.0, text="Starting...")
        # Digest for the scheduled role, else the profile's target role
        role = schedule.target_role or st.session_state.get("target_role", "")
        record = scheduler.run_job(
            schedule.model_copy(update={"target_role": role}), "manual",
            on_progress=lambda fraction, text: bar.progress(fraction, text=text),
        )
        show_counts(record)

# --- 2. Schedule ---
st.header("Schedule")
intervals = list(config.SCHEDULE_INTERVALS)
with st.form("schedule"):
    enabled = st.toggle("Scheduled updates on", value=schedule.enabled, help="Off = paused; settings are kept.")
    interval = st.selectbox(
        "Interval",
        intervals,
        index=intervals.index(schedule.interval_minutes) if schedule.interval_minutes in intervals else 1,
        format_func=config.SCHEDULE_INTERVALS.get,
    )
    role = st.text_input(
        "Target role for the digest",
        value=schedule.target_role or st.session_state.get("target_role", ""),
        placeholder="e.g. Web developer",
    )
    save = st.form_submit_button("Save schedule")

if save:
    guard = check_user_input(role) if role.strip() else None
    if guard and not guard.ok:
        st.warning(guard.reason)
    else:
        schedule = Schedule(enabled=enabled, interval_minutes=interval, target_role=role.strip())
        scheduler.save_schedule(schedule)
        st.success("Schedule saved." if enabled else "Schedule saved (paused).")

if st.button("Cancel schedule", help="Turn scheduled updates off and clear interval and target role."):
    schedule = Schedule()
    scheduler.save_schedule(schedule)
    st.success("Schedule cancelled.")

history = scheduler.load_history()  # after a manual run or a save
planned = scheduler.next_run(schedule, history, now)
cols = st.columns(2)
with cols[0]:
    if planned is None:
        st.markdown("**Next run:** paused")
    elif planned <= now:
        st.markdown("**Next run:** due now (at the worker's next check)")
    else:
        st.markdown(f"**Next run:** {fmt_time(planned)}")
with cols[1]:
    seen = scheduler.worker_seen(history, now)
    if seen is not None and seen <= config.WORKER_ALIVE_S:
        st.markdown(f"**Worker:** 🟢 running (seen {seen:.0f} s ago)")
    else:
        last = "never" if seen is None else f"{seen / 60:.0f} min ago"
        st.markdown(f"**Worker:** 🔴 not running (last seen: {last})")
if schedule.enabled and (seen is None or seen > config.WORKER_ALIVE_S):
    st.warning(f"Scheduled runs only happen while the worker runs. Start it in a terminal: `{WORKER_COMMAND}`")

# --- 3. Run history ---
st.header("Run history")
if not history.runs:
    st.info("No runs yet. Click 'Update now' or start the worker.")
else:
    rows = [
        {
            "Time": fmt_time(r.time),
            "Trigger": r.trigger,
            "Status": STATUS_ICONS[r.status],
            "Fetched": r.fetched,
            "Duplicates": r.duplicates,
            "IT ads": r.it_jobs,
            "New": r.new,
            "Updated": r.updated,
            "Unchanged": r.unchanged,
            "Digest": len(r.digest),
            "Errors": "; ".join(r.errors),
        }
        for r in reversed(history.runs)
    ]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    # --- 4. Latest digest ---
    st.header("Latest digest")
    latest = next((r for r in reversed(history.runs) if r.target_role), None)
    if latest is None:
        st.info("No digest yet: set a target role in the schedule.")
    else:
        show_digest(latest)

st.caption("Live jobs from [Arbeitnow](https://www.arbeitnow.com) (free public job board API).")
