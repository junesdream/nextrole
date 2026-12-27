"""Analytics: usage, cost, latency and quality from the event log and docs/rag-evaluation.md.

Login required, as in the Streamlit page (ui/analytics.py). The numbers cover all users;
events hold only metadata. No LLM calls.
"""
import json
from datetime import date
from typing import Annotated, Any

import pandas as pd
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from nextrole import analytics
from nextrole.api.auth import get_current_user

router = APIRouter(prefix="/analytics", tags=["analytics"], dependencies=[Depends(get_current_user)])

Rows = list[dict[str, Any]]


class Report(BaseModel):
    """Aggregations of the filtered events."""

    kpis: dict[str, float]
    cost_per_day: Rows  # date, model, calls, cost
    latency: Rows  # step, kind, avg_s, count
    tools: Rows  # tool, calls
    languages: Rows  # language, requests
    occupations: Rows  # occupation, matches
    blocks: Rows  # date, block, count
    recovery: Rows  # date, event, count
    live_runs: Rows  # run, new, updated, unchanged, errors


class AnalyticsResponse(BaseModel):
    models: list[str]  # all models in the log (fixed order = fixed colors)
    first: date | None  # None: no events yet
    last: date | None
    report: Report | None  # None: no events, or none for this filter
    rag: Rows  # strategy and metrics of the offline evaluation


def _records(df: pd.DataFrame) -> Rows:
    """JSON-safe rows (NaN -> null, numpy types -> numbers, dates -> YYYY-MM-DD)."""
    if "date" in df:
        df = df.assign(date=df["date"].astype(str))
    return json.loads(df.to_json(orient="records"))


def _report(df: pd.DataFrame) -> Report:
    runs = analytics.live_update_runs(df)
    if not runs.empty:
        runs = runs.assign(run=runs["timestamp"].dt.strftime("%Y-%m-%d %H:%M")).drop(columns="timestamp")
    return Report(
        kpis=analytics.kpis(df),
        cost_per_day=_records(analytics.cost_calls_per_day(df)),
        latency=_records(analytics.latency_per_step(df)),
        tools=_records(analytics.tool_usage(df)),
        languages=_records(analytics.languages(df)),
        occupations=_records(analytics.top_occupations(df)),
        blocks=_records(analytics.blocks_over_time(df)),
        recovery=_records(analytics.recovery_over_time(df)),
        live_runs=[] if runs.empty else _records(runs),
    )


@router.get("")
def get_analytics(
    start: date | None = None,
    end: date | None = None,
    model: Annotated[list[str] | None, Query()] = None,  # absent: all; "model=": none
) -> AnalyticsResponse:
    rag = _records(analytics.load_rag_results())
    events = analytics.load_events()
    if events.empty:
        return AnalyticsResponse(models=[], first=None, last=None, report=None, rag=rag)
    all_models = analytics.models(events)
    first, last = events["date"].min(), events["date"].max()
    df = analytics.filter_events(events, start or first, end or last, all_models if model is None else model)
    return AnalyticsResponse(
        models=all_models, first=first, last=last, report=None if df.empty else _report(df), rag=rag
    )
