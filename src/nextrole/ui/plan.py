"""Skill gap & plan page: run the fixed analysis and show a learning plan."""
import time
from datetime import date
from time import perf_counter

import altair as alt
import pandas as pd
import streamlit as st

from nextrole import config
from nextrole.analysis import AnalysisProgress, AnalysisResult, run_analysis_steps
from nextrole.export import plan_to_csv, plan_to_json, plan_to_pdf
from nextrole.integrations.context7 import fetch_snippet, find_resources
from nextrole.limits import check_request
from nextrole.monitoring import log_event
from nextrole.resilience import call_tool, is_tool_error
from nextrole.tools.learning_plan import (
    LearningPlan,
    PlanStep,
    add_resource,
    create_learning_plan,
)
from nextrole.ui import require_profile

NICE_TO_HAVE_TOP = 15
PLAN_STEP = "create_learning_plan"
STATUS_ICONS = {"done": "✅", "failed": "⚠️", "not run": "⏸️"}


def skill_table(title: str, skills: list[str], top: int | None = None) -> None:
    """Table of skills; with top, the rest goes into an expander."""
    st.markdown(f"**{title}** ({len(skills)})")
    shown, rest = (skills[:top], skills[top:]) if top else (skills, [])
    st.dataframe(pd.DataFrame({"Skill": shown}), hide_index=True, width="stretch")
    if rest:
        with st.expander(f"{len(rest)} more"):
            st.dataframe(pd.DataFrame({"Skill": rest}), hide_index=True, width="stretch")


def get_analysis(cv_text: str, target_role: str, status) -> AnalysisProgress:
    """Run the analysis once per (cv_text, target_role). Finished steps stay in the session,
    so after a failure only the failed step and the steps after it run again."""
    cache = st.session_state.setdefault("analysis_cache", {})
    key = (cv_text, target_role)
    progress = cache.get(key)
    if progress is not None:
        for name, seconds in progress.step_durations.items():
            st.write(f"✅ {name} – {seconds:.1f} s (saved)")
        if progress.complete:
            return progress

    def on_step(name: str) -> None:
        status.update(label=f"Running {name}...")

    def on_step_done(name: str, seconds: float) -> None:
        # Each finished step stays in the status list with its duration
        st.write(f"✅ {name} – {seconds:.1f} s")

    cache[key] = run_analysis_steps(
        cv_text, target_role, progress, on_step=on_step, on_step_done=on_step_done,
        run_config={"callbacks": [st.session_state["usage"]]},
    )
    if cache[key].error:
        st.write(f"⚠️ {cache[key].error.step} failed: {cache[key].error.reason}")
    return cache[key]


def get_plan(analysis: AnalysisResult, cv_text: str, language: str, status) -> LearningPlan | dict:
    """Create the learning plan once per (cv_text, target_role, language).

    Returns the plan, or the error result of resilience.call_tool (not cached, so a retry runs it again).
    """
    cache = st.session_state.setdefault("plan_cache", {})
    key = (cv_text, analysis.target_role, language)
    if key in cache:
        st.write(f"✅ {PLAN_STEP} (saved)")
        return cache[key]

    status.update(label="Creating learning plan...")
    start = perf_counter()
    plan = call_tool(
        PLAN_STEP, create_learning_plan, analysis, language, run_config={"callbacks": [st.session_state["usage"]]}
    )
    if is_tool_error(plan):
        st.write(f"⚠️ {PLAN_STEP} failed: {plan['reason']}")
        return plan
    cache[key] = plan
    st.write(f"✅ {PLAN_STEP} – {perf_counter() - start:.1f} s")
    return plan


def show_steps(progress: AnalysisProgress, plan_error: dict | None, has_plan: bool) -> None:
    """✅ done / ⚠️ failed / ⏸️ not run, for the analysis steps and the learning plan."""
    rows = list(progress.statuses())
    rows.append((PLAN_STEP, "done" if has_plan else "failed" if plan_error else "not run"))
    reasons = {progress.error.step: progress.error.reason} if progress.error else {}
    if plan_error:
        reasons[PLAN_STEP] = plan_error["reason"]
    for step, state in rows:
        detail = ""
        if state == "done" and step in progress.step_durations:
            detail = f" – {progress.step_durations[step]:.1f} s"
        elif state == "failed":
            detail = f" – failed: {reasons.get(step, 'unknown error')}"
        elif state == "not run":
            detail = " – not run (needs the steps above)"
        st.markdown(f"{STATUS_ICONS[state]} **{step}**{detail}")


def request_retry() -> None:
    # Button callback: runs before the next script run, which then resumes the analysis
    st.session_state["retry_analysis"] = True


def votes_chart(votes: dict[str, int]) -> None:
    """Horizontal bars, largest first: which occupations the role search matched."""
    df = pd.DataFrame({"Occupation": list(votes), "Search hits": list(votes.values())})
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadiusEnd=4)
        .encode(
            x=alt.X("Search hits:Q", axis=alt.Axis(tickMinStep=1)),
            y=alt.Y("Occupation:N", sort="-x", title=None),
            tooltip=["Occupation", "Search hits"],
        )
    )
    st.altair_chart(chart, width="stretch")


def download_buttons(plan: LearningPlan, analysis: AnalysisResult) -> None:
    name = f"nextrole-plan-{date.today().isoformat()}"
    cols = st.columns(3)
    # on_click="ignore": downloading does not rerun the page
    cols[0].download_button(
        "Download plan (PDF)", plan_to_pdf(plan, analysis),
        file_name=f"{name}.pdf", mime="application/pdf", on_click="ignore",
    )
    cols[1].download_button(
        "Download plan (CSV)", plan_to_csv(plan, analysis.target_role),
        file_name=f"{name}.csv", mime="text/csv", on_click="ignore",
    )
    cols[2].download_button(
        "Download plan (JSON)", plan_to_json(plan, analysis),
        file_name=f"{name}.json", mime="application/json", on_click="ignore",
    )


def step_resources(i: int, step: PlanStep) -> None:
    """Accepted resources of a step, plus Context7: search -> choose a library -> "Add to plan"."""
    if step.resources:
        st.markdown("**Resources:** " + " · ".join(f"[{r['title']}]({r['url']})" for r in step.resources))

    # Proposals and excerpts survive reruns (radio choice, link text); key = step number + skill
    proposals = st.session_state.setdefault("context7_proposals", {})
    key = f"{i}:{step.skill}"
    if st.button("Find learning resources (Context7)", key=f"c7_find_{key}"):
        # Mapping the skill to a library is an LLM call -> same limits as other requests
        ok, reason = check_request(
            st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time()
        )
        if not ok:
            st.warning(reason)
        else:
            with st.spinner(f"Searching Context7 for '{step.skill}'..."):
                proposals[key] = find_resources(
                    step.skill, run_config={"callbacks": [st.session_state["usage"]]}
                )

    proposal = proposals.get(key)
    if proposal is None:
        return
    if proposal.status == "error":
        st.error(f"Could not load resources: {proposal.error} The plan is unchanged.")
        return
    if proposal.status in ("not_applicable", "not_found"):
        st.info(f"{proposal.message} The plan is unchanged.")
        return

    with st.container(border=True):
        by_id = {c.library_id: c for c in proposal.candidates}
        chosen = by_id[st.radio(
            f"Context7 libraries for **{proposal.library_name}**",
            list(by_id),
            format_func=lambda library_id: f"{by_id[library_id].title} – {by_id[library_id].url}",
            key=f"c7_choice_{key}",
        )]
        st.markdown(f"[Open {chosen.title} on Context7]({chosen.url})")

        # Only the chosen library is fetched (once per library)
        snippets = st.session_state.setdefault("context7_snippets", {})
        if chosen.library_id not in snippets:
            with st.spinner(f"Loading {chosen.title} docs..."):
                snippets[chosen.library_id] = fetch_snippet(chosen, step.skill)
        docs = snippets[chosen.library_id]
        if docs.error:
            st.warning(f"Could not load the docs excerpt: {docs.error}")
        elif docs.snippet:
            st.text(docs.snippet)

        title = st.text_input(
            "Link text", value=f"{chosen.title} docs", key=f"c7_title_{key}_{chosen.library_id}"
        )
        if st.button("Add to plan", key=f"c7_add_{key}"):
            resource = {"title": title.strip() or chosen.title, "url": chosen.url, "library": chosen.title}
            if add_resource(step, resource):
                st.rerun()  # show the new resource in the list above
            st.info("This resource is already in the plan.")


def show_results(analysis: AnalysisResult, plan: LearningPlan) -> None:
    occ = analysis.occupation
    gap = analysis.gap
    st.subheader(f"Matched occupation: {occ.occupation}")
    st.caption(f"Based on {occ.ad_count} job ads for the role '{analysis.target_role}'.")

    cols = st.columns(4)
    cols[0].metric("Match score", f"{occ.match_score:.0%}")
    cols[1].metric("Skills you have", len(gap.have))
    cols[2].metric("Missing (required)", len(gap.missing))
    cols[3].metric("Missing (nice to have)", len(gap.optional_missing))
    if occ.match_score < 0.5:
        st.warning("The occupation match is uncertain. Try a more specific target role.")

    st.markdown("**Occupation votes** (search hits per occupation)")
    votes_chart(occ.votes)

    cols = st.columns(3)
    with cols[0]:
        skill_table("Have", gap.have)
    with cols[1]:
        skill_table("Missing", gap.missing)
    with cols[2]:
        skill_table("Nice to have", gap.optional_missing, top=NICE_TO_HAVE_TOP)

    with st.expander(f"Covered skills ({len(analysis.coverage.covered)})"):
        if analysis.coverage.covered:
            st.dataframe(
                pd.DataFrame([c.model_dump() for c in analysis.coverage.covered]).rename(
                    columns={"required_skill": "Required skill", "covered_by": "Covered by", "reason": "Reason"}
                ),
                hide_index=True,
                width="stretch",
            )
        else:
            st.write("No skills were counted as covered.")

    st.subheader("Learning plan")
    st.write(plan.summary)
    for i, step in enumerate(plan.steps, 1):
        with st.container(border=True):
            unit = "week" if step.duration_weeks == 1 else "weeks"
            st.markdown(f"**{i}. {step.skill}** · {step.duration_weeks} {unit}")
            st.markdown(f"**Why:** {step.why}")
            st.markdown(f"**Action:** {step.action}")
            if step.evidence_ad_ids:
                st.caption("Evidence: " + ", ".join(f"ad {a}" for a in step.evidence_ad_ids))
            step_resources(i, step)
    download_buttons(plan, analysis)

    with st.expander(f"Sources ({len(analysis.jobs.hits)} job ads)"):
        for h in analysis.jobs.hits:
            st.markdown(f"**Ad {h.ad_id}** · {h.esco_label} · {config.SCORE_LABEL} {h.score:.3f}")
            st.caption(h.snippet)


st.title("Skill gap & plan")

require_profile()

st.caption(f"Target role: {st.session_state['target_role']}")
profile_key = (
    st.session_state["cv_text"],
    st.session_state["target_role"],
    st.session_state["language"],
    st.session_state["model"],
)


def needs_llm() -> bool:
    """True if analysis or plan is not saved yet (saved results cost nothing)."""
    cv_text, role, language = profile_key[:3]
    progress = st.session_state.get("analysis_cache", {}).get((cv_text, role))
    return progress is None or not progress.complete or (
        cv_text, role, language
    ) not in st.session_state.get("plan_cache", {})


limit_ok, limit_reason = True, None
analyze = st.button("Analyze my profile", type="primary")
retry = st.session_state.pop("retry_analysis", False)
run_now = analyze or retry
if run_now and needs_llm():
    limit_ok, limit_reason = check_request(
        st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time()
    )
if run_now and not limit_ok:
    st.warning(limit_reason)
elif run_now:
    if retry:
        failed = st.session_state.get("analysis_cache", {}).get(profile_key[:2])
        log_event("retry", step="analysis", trigger="user",
                  from_step=failed.error.step if failed and failed.error else PLAN_STEP)
    st.session_state["analysis_run"] = profile_key  # last profile we tried (for the step list below)
    st.session_state["plan_error"] = None
    try:
        with st.status("Analyzing...", expanded=True) as status:
            cv_text = st.session_state["cv_text"]
            progress = get_analysis(cv_text, st.session_state["target_role"], status)
            # The plan needs every analysis result: never built from a partial analysis
            plan = get_plan(progress.result(), cv_text, st.session_state["language"], status) if progress.complete else None
            ok = progress.complete and not is_tool_error(plan)
            status.update(
                label="Done" if ok else "Incomplete: a step failed",
                state="complete" if ok else "error",
                expanded=False,
            )
    except (RuntimeError, ValueError) as e:
        log_event("error", step="analysis", error=type(e).__name__)
        st.error(f"Sorry, the analysis failed: {e}")
    else:
        if ok:
            # Result shown on reruns (e.g. opening an expander) without clicking again
            st.session_state["analysis"] = progress.result()
            st.session_state["learning_plan"] = plan
            st.session_state["analysis_profile"] = profile_key
        elif is_tool_error(plan):
            st.session_state["plan_error"] = plan

# Last run for this profile incomplete: step list + retry instead of (old or partial) results
progress = (
    st.session_state.get("analysis_cache", {}).get(profile_key[:2])
    if st.session_state.get("analysis_run") == profile_key else None
)
plan_error = st.session_state.get("plan_error")
has_plan = profile_key[:3] in st.session_state.get("plan_cache", {})
if progress is not None and not (progress.complete and has_plan):
    st.subheader("Analysis incomplete")
    show_steps(progress, plan_error, has_plan)
    error = progress.error or plan_error
    st.warning(
        "Some steps failed, so no skill gap or learning plan is shown. "
        "Finished steps are kept; a retry starts at the failed step."
    )
    retryable = progress.error.retryable if progress.error else bool(plan_error and plan_error["retryable"])
    if retryable:
        st.button("Retry failed steps", type="primary", on_click=request_retry, icon="🔁")
    elif error:
        st.info("This step fails again with the same input. Please check your profile (CV and target role).")
elif "analysis" in st.session_state:
    if st.session_state.get("analysis_profile") != profile_key:
        st.warning("Your profile, language or model changed. Click 'Analyze my profile' to update.")
    show_results(st.session_state["analysis"], st.session_state["learning_plan"])
