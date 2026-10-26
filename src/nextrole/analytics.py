"""Aggregations for the Analytics page (pure functions on a DataFrame of events, no Streamlit).

Events come from logs/events.jsonl (monitoring.log_event). A "request" is one user action that passed
the limits (chat turn, analysis, search, Context7, live update); its events share a request_id.
"""
import json
import re
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from nextrole import config

EVENT_COLUMNS = [
    "type", "timestamp", "step", "tool", "model", "input_tokens", "output_tokens", "cost", "duration_s",
    "language", "target_occupation", "request_id", "user_hash",
]


def load_events(path: Path | None = None) -> pd.DataFrame:
    """All events as a DataFrame (+ local "date" column); empty with the standard columns if there are none.

    Broken lines (e.g. a write cut off by a crash) are skipped.
    """
    path = path or config.EVENTS_FILE
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(row, dict):
                rows.append(row)
    df = pd.DataFrame(rows)
    for column in EVENT_COLUMNS:
        if column not in df:
            df[column] = None
    local_tz = datetime.now().astimezone().tzinfo
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True, errors="coerce").dt.tz_convert(local_tz)
    df = df.dropna(subset=["timestamp"]).sort_values("timestamp").reset_index(drop=True)
    df["date"] = df["timestamp"].dt.date
    for column in ("input_tokens", "output_tokens", "cost", "duration_s"):
        df[column] = pd.to_numeric(df[column], errors="coerce")
    return df


def models(df: pd.DataFrame) -> list[str]:
    """Models in the events: configured models first (fixed order = fixed chart colors), then others."""
    found = set(df["model"].dropna())
    known = [m for m in config.AVAILABLE_MODELS.values() if m in found]
    return known + sorted(found - set(known))


def filter_events(
    df: pd.DataFrame, start: date | None = None, end: date | None = None, selected_models: list[str] | None = None
) -> pd.DataFrame:
    """Events from start to end (inclusive). Events without a model (live updates) pass the model filter."""
    mask = pd.Series(True, index=df.index)
    if start is not None:
        mask &= df["date"] >= start
    if end is not None:
        mask &= df["date"] <= end
    if selected_models is not None:
        mask &= df["model"].isna() | df["model"].isin(selected_models)
    return df[mask]


def _of_type(df: pd.DataFrame, event_type: str) -> pd.DataFrame:
    return df[df["type"] == event_type]


def kpis(df: pd.DataFrame) -> dict[str, float]:
    """requests, total_cost, avg_cost_per_answer, avg_latency_s (per LLM call), error_rate, guard_blocks, rate_limits."""
    llm = _of_type(df, "llm_call")
    request_ids = df["request_id"].dropna()
    requests = request_ids.nunique()
    # Cost per answer: requests that made at least one LLM call
    per_request = llm.dropna(subset=["request_id"]).groupby("request_id")["cost"].sum()
    failed = _of_type(df, "error")["request_id"].dropna().nunique()
    return {
        "requests": int(requests),
        "total_cost": float(llm["cost"].sum()),
        "avg_cost_per_answer": float(per_request.mean()) if len(per_request) else 0.0,
        "avg_latency_s": float(llm["duration_s"].mean()) if llm["duration_s"].notna().any() else 0.0,
        "error_rate": failed / requests if requests else 0.0,
        "guard_blocks": len(_of_type(df, "guard_block")),
        "rate_limits": len(_of_type(df, "rate_limit")),
    }


def cost_calls_per_day(df: pd.DataFrame) -> pd.DataFrame:
    """date, model, calls, cost of LLM calls."""
    llm = _of_type(df, "llm_call")
    if llm.empty:
        return pd.DataFrame(columns=["date", "model", "calls", "cost"])
    return (
        llm.groupby(["date", "model"])
        .agg(calls=("type", "size"), cost=("cost", "sum"))
        .reset_index()
    )


def latency_per_step(df: pd.DataFrame) -> pd.DataFrame:
    """step, kind ("LLM call" | "Tool" | "Analysis step"), avg_s, count; slowest first."""
    parts = []
    llm = _of_type(df, "llm_call")
    if not llm.empty:
        parts.append(pd.DataFrame({"step": llm["step"], "kind": "LLM call", "seconds": llm["duration_s"]}))
    tools = _of_type(df, "tool_call")
    if not tools.empty:
        parts.append(pd.DataFrame({"step": tools["tool"], "kind": "Tool", "seconds": tools["duration_s"]}))
    # Analysis events hold the duration of every pipeline step in "steps"
    if "steps" in df:
        rows = [
            {"step": name, "kind": "Analysis step", "seconds": seconds}
            for steps in _of_type(df, "analysis")["steps"]
            if isinstance(steps, dict)
            for name, seconds in steps.items()
        ]
        if rows:
            parts.append(pd.DataFrame(rows))
    if not parts:
        return pd.DataFrame(columns=["step", "kind", "avg_s", "count"])
    all_steps = pd.concat(parts).dropna(subset=["step", "seconds"])
    return (
        all_steps.groupby(["step", "kind"])
        .agg(avg_s=("seconds", "mean"), count=("seconds", "size"))
        .reset_index()
        .sort_values("avg_s", ascending=False, ignore_index=True)
    )


def _counts(values: pd.Series, name: str, label: str) -> pd.DataFrame:
    counts = values.dropna().value_counts()
    return pd.DataFrame({name: counts.index, label: counts.to_numpy()})


def tool_usage(df: pd.DataFrame) -> pd.DataFrame:
    """tool, calls; most used first."""
    return _counts(_of_type(df, "tool_call")["tool"], "tool", "calls")


def languages(df: pd.DataFrame) -> pd.DataFrame:
    """language, requests (one per request_id)."""
    per_request = df.dropna(subset=["request_id", "language"]).drop_duplicates("request_id")
    return _counts(per_request["language"], "language", "requests")


def top_occupations(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    """occupation, matches: occupations matched by analyses and by the agent's get_occupation_requirements."""
    matches = df[
        (df["type"] == "analysis")
        | ((df["type"] == "tool_call") & (df["tool"] == "get_occupation_requirements"))
    ]
    return _counts(matches["target_occupation"], "occupation", "matches").head(n)


def blocks_over_time(df: pd.DataFrame) -> pd.DataFrame:
    """date, block (e.g. "guard: injection", "limit: rate"), count."""
    blocks = df[df["type"].isin(["guard_block", "rate_limit"])]
    if blocks.empty:
        return pd.DataFrame(columns=["date", "block", "count"])
    reason = blocks["reason"] if "reason" in blocks else pd.Series("?", index=blocks.index)
    prefix = blocks["type"].map({"guard_block": "guard", "rate_limit": "limit"})
    labelled = pd.DataFrame({"date": blocks["date"], "block": prefix + ": " + reason.fillna("?").astype(str)})
    return labelled.groupby(["date", "block"]).size().reset_index(name="count")


RECOVERY_TYPES = ["error", "retry", "fallback"]


def recovery_over_time(df: pd.DataFrame) -> pd.DataFrame:
    """date, event ("error" | "retry" | "fallback"), count: failures and how NextRole recovered."""
    events = df[df["type"].isin(RECOVERY_TYPES)]
    if events.empty:
        return pd.DataFrame(columns=["date", "event", "count"])
    return events.groupby(["date", "type"]).size().reset_index(name="count").rename(columns={"type": "event"})


def live_update_runs(df: pd.DataFrame) -> pd.DataFrame:
    """One row per live update run: timestamp, new, updated, unchanged, errors."""
    columns = ["new", "updated", "unchanged", "errors"]
    runs = _of_type(df, "live_update")
    if runs.empty:
        return pd.DataFrame(columns=["timestamp", *columns])
    out = runs[["timestamp"]].copy()
    for column in columns:
        out[column] = pd.to_numeric(runs[column], errors="coerce").fillna(0).astype(int) if column in runs else 0
    return out.reset_index(drop=True)


# --- RAG quality (docs/rag-evaluation.md) ---

RAG_EVALUATION_FILE = config.PROJECT_ROOT / "docs" / "rag-evaluation.md"


def parse_rag_results(markdown: str) -> pd.DataFrame:
    """The table under "## Results" as numbers: strategy, hit_rate, ..., avg latency (s)."""
    section = re.search(r"^## Results\s*$(.*?)(?=^## |\Z)", markdown, re.MULTILINE | re.DOTALL)
    if not section:
        return pd.DataFrame()
    lines = [line.strip() for line in section.group(1).splitlines() if line.strip().startswith("|")]
    if len(lines) < 3:
        return pd.DataFrame()

    def cells(line: str) -> list[str]:
        return [c.strip() for c in line.strip("|").split("|")]

    header = cells(lines[0])
    rows = [cells(line) for line in lines[2:]]  # lines[1] is the |---| separator
    df = pd.DataFrame(rows, columns=header)
    for column in header[1:]:
        # "13.6 s" -> 13.6
        df[column] = pd.to_numeric(df[column].str.replace(r"[^\d.]", "", regex=True), errors="coerce")
    if "avg latency" in df:
        df = df.rename(columns={"avg latency": "avg latency (s)"})
    return df


def load_rag_results(path: Path | None = None) -> pd.DataFrame:
    path = path or RAG_EVALUATION_FILE
    return parse_rag_results(path.read_text(encoding="utf-8")) if path.exists() else pd.DataFrame()
