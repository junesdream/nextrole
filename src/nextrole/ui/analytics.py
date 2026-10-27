"""Analytics page: usage, cost, latency and quality from logs/events.jsonl and docs/rag-evaluation.md."""
import altair as alt
import pandas as pd
import streamlit as st

from nextrole import analytics

# Fixed categorical order: a model keeps its color when the filter hides other models
SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
SINGLE_COLOR = SERIES_COLORS[0]
BAR = {"cornerRadiusEnd": 4}


def color_scale(domain: list[str]) -> alt.Scale:
    return alt.Scale(domain=domain, range=SERIES_COLORS[: len(domain)] or [SINGLE_COLOR])


def ranked_bars(df: pd.DataFrame, category: str, value: str, title: str) -> None:
    """Horizontal bars, largest first, one color (the section title names the measure)."""
    chart = (
        alt.Chart(df)
        .mark_bar(color=SINGLE_COLOR, **BAR)
        .encode(
            x=alt.X(f"{value}:Q", title=title, axis=alt.Axis(tickMinStep=1)),
            y=alt.Y(f"{category}:N", sort="-x", title=None),
            tooltip=[category, value],
        )
    )
    st.altair_chart(chart, width="stretch")


def per_day_grouped(
    df: pd.DataFrame, value: str, title: str, fmt: str, series: str, series_title: str, domain: list[str]
) -> None:
    """One group of side-by-side bars per day (date as a category, so a single day also gets normal bars)."""
    days = df.assign(day=df["date"].astype(str))
    chart = (
        alt.Chart(days)
        .mark_bar(**BAR)
        .encode(
            x=alt.X("day:O", title=None, sort="ascending", axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset(f"{series}:N", sort=domain),
            # Counts ("d") get whole-number ticks
            y=alt.Y(f"{value}:Q", title=title, stack=None,
                    axis=alt.Axis(tickMinStep=1) if fmt == "d" else alt.Axis()),
            color=alt.Color(f"{series}:N", scale=color_scale(domain), title=series_title),
            tooltip=[alt.Tooltip("day:O", title="Day"), series, alt.Tooltip(f"{value}:Q", format=fmt)],
        )
    )
    st.altair_chart(chart, width="stretch")


def per_day_by_model(df: pd.DataFrame, value: str, title: str, fmt: str, model_domain: list[str]) -> None:
    per_day_grouped(df, value, title, fmt, "model", "Model", model_domain)


def show_kpis(df: pd.DataFrame) -> None:
    k = analytics.kpis(df)
    cols = st.columns(6)
    cols[0].metric("Requests", k["requests"], help="User actions that passed the rate limit and budget.")
    cols[1].metric("Total cost", f"USD {k['total_cost']:.4f}", help="LLM calls only (embeddings not counted).")
    cols[2].metric("Avg cost per answer", f"USD {k['avg_cost_per_answer']:.4f}")
    cols[3].metric("Avg latency", f"{k['avg_latency_s']:.1f} s", help="Per LLM call.")
    cols[4].metric("Error rate", f"{k['error_rate']:.0%}", help="Share of requests with at least one error.")
    cols[5].metric("Guard blocks", k["guard_blocks"], help=f"Rate limit / budget blocks: {k['rate_limits']}")


def show_rag_quality() -> None:
    st.header("RAG quality")
    rag = analytics.load_rag_results()
    if rag.empty:
        st.info("No results found in docs/rag-evaluation.md.")
        return
    st.caption("Offline evaluation, 8 questions (docs/rag-evaluation.md). Higher is better except latency.")
    st.dataframe(rag, hide_index=True, width="stretch")
    # Latency has another unit: table only, so the bars share one 0–1 scale
    metrics = [c for c in rag.columns if c not in ("strategy", "avg latency (s)")]
    long = rag.melt(id_vars="strategy", value_vars=metrics, var_name="metric", value_name="score")
    strategies = list(rag["strategy"])
    chart = (
        alt.Chart(long)
        .mark_bar(**BAR)
        .encode(
            x=alt.X("metric:N", title=None, sort=metrics, axis=alt.Axis(labelAngle=0)),
            xOffset=alt.XOffset("strategy:N", sort=strategies),
            y=alt.Y("score:Q", title="Score", scale=alt.Scale(domain=[0, 1])),
            color=alt.Color("strategy:N", scale=color_scale(strategies), title="Strategy",
                            legend=alt.Legend(orient="top")),
            tooltip=["strategy", "metric", alt.Tooltip("score:Q", format=".2f")],
        )
    )
    st.altair_chart(chart, width="stretch")


st.title("Analytics")
if not st.session_state.get("user_id"):
    st.info("Please log in to see analytics.")
    st.stop()
st.caption(
    "Usage, cost and quality of NextRole from logs/events.jsonl. "
    "Events hold only metadata (no CV text, questions or answers); users appear as a hash."
)

events = analytics.load_events()
if events.empty:
    st.info(
        "No events yet. Use the Chat, Skill gap & plan, Knowledge base or Live updates page, "
        "then come back here."
    )
    show_rag_quality()
    st.stop()

# --- Filters ---
all_models = analytics.models(events)
cols = st.columns([1, 2])
first, last = events["date"].min(), events["date"].max()
picked = cols[0].date_input("Date range", value=(first, last), min_value=first, max_value=last)
start, end = (picked[0], picked[-1]) if isinstance(picked, tuple) and picked else (first, last)
selected = cols[1].multiselect("Model", all_models, default=all_models)
df = analytics.filter_events(events, start, end, selected)
if df.empty:
    st.info("No events for this filter.")
    show_rag_quality()
    st.stop()

show_kpis(df)

# --- Cost and calls ---
st.header("Cost and calls per day")
per_day = analytics.cost_calls_per_day(df)
if per_day.empty:
    st.info("No LLM calls in this range.")
else:
    cols = st.columns(2)
    with cols[0]:
        st.markdown("**Cost (USD)**")
        per_day_by_model(per_day, "cost", "USD", ".4f", all_models)
    with cols[1]:
        st.markdown("**LLM calls**")
        per_day_by_model(per_day, "calls", "Calls", "d", all_models)

# --- Latency ---
st.header("Latency per step")
latency = analytics.latency_per_step(df)
if latency.empty:
    st.info("No timed steps in this range.")
else:
    kinds = ["LLM call", "Tool", "Analysis step"]
    chart = (
        alt.Chart(latency)
        .mark_bar(**BAR)
        .encode(
            # Side by side per kind (yOffset), not stacked: a step can be an LLM call and an analysis step
            x=alt.X("avg_s:Q", title="Average latency (seconds)", stack=None),
            y=alt.Y("step:N", sort="-x", title=None),
            yOffset=alt.YOffset("kind:N", sort=kinds),
            color=alt.Color("kind:N", scale=color_scale(kinds), title="Kind", legend=alt.Legend(orient="top")),
            tooltip=["step", "kind", alt.Tooltip("avg_s:Q", title="avg s", format=".2f"), "count"],
        )
    )
    st.altair_chart(chart, width="stretch")

# --- Usage ---
cols = st.columns(2)
with cols[0]:
    st.header("Tool usage")
    tools = analytics.tool_usage(df)
    if tools.empty:
        st.info("The agent used no tools in this range.")
    else:
        ranked_bars(tools, "tool", "calls", "Calls")
with cols[1]:
    st.header("Languages")
    langs = analytics.languages(df)
    if langs.empty:
        st.info("No requests in this range.")
    else:
        ranked_bars(langs, "language", "requests", "Requests")

st.header("Top matched occupations")
occupations = analytics.top_occupations(df)
if occupations.empty:
    st.info("No occupation matches yet (analysis or get_occupation_requirements).")
else:
    ranked_bars(occupations, "occupation", "matches", "Matches")

# --- Blocks ---
st.header("Guard and rate limit blocks")
blocks = analytics.blocks_over_time(df)
if blocks.empty:
    st.success("No blocked requests in this range.")
else:
    kinds = sorted(blocks["block"].unique())
    per_day_grouped(blocks, "count", "Blocks", "d", "block", "Block", kinds)

# --- Failures and recovery ---
st.header("Failures, retries and fallbacks")
recovery = analytics.recovery_over_time(df)
if recovery.empty:
    st.success("No failures in this range.")
else:
    per_day_grouped(recovery, "count", "Events", "d", "event", "Event", analytics.RECOVERY_TYPES)

# --- Live updates ---
st.header("Live updates")
runs = analytics.live_update_runs(df)
if runs.empty:
    st.info("No live update runs in this range.")
else:
    runs["run"] = runs["timestamp"].dt.strftime("%Y-%m-%d %H:%M")
    long = runs.melt(id_vars="run", value_vars=["new", "updated"], var_name="ads", value_name="count")
    chart = (
        alt.Chart(long)
        .mark_bar(**BAR)
        .encode(
            x=alt.X("run:O", title="Run", sort=list(runs["run"])),
            y=alt.Y("count:Q", title="Ads", stack=True, axis=alt.Axis(tickMinStep=1)),
            color=alt.Color("ads:N", scale=color_scale(["new", "updated"]), title="Ads"),
            tooltip=["run", "ads", "count"],
        )
    )
    st.altair_chart(chart, width="stretch")
    with st.expander("Runs as table"):
        st.dataframe(runs[["run", "new", "updated", "unchanged", "errors"]], hide_index=True, width="stretch")

show_rag_quality()
