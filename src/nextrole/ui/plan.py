"""Skill gap & plan page: run the fixed analysis and show a learning plan."""
import re
import time
from datetime import date
from time import perf_counter

import altair as alt
import pandas as pd
import streamlit as st

from nextrole import config
from nextrole.analysis import (
    AnalysisProgress,
    AnalysisResult,
    compare_occupation,
    run_analysis_steps,
)
from nextrole.export import plan_to_csv, plan_to_json, plan_to_pdf
from nextrole.integrations import github_issues
from nextrole.integrations.context7 import fetch_snippet, find_resources, library_labels
from nextrole.limits import check_request
from nextrole.monitoring import log_event, user_hash
from nextrole.resilience import call_tool, is_tool_error
from nextrole.runtime import current_user_id
from nextrole.text_utils import shorten_preview
from nextrole.tools.learning_plan import (
    MAX_FOCUS_SKILLS,
    LearningPlan,
    PlanStep,
    add_resource,
    create_learning_plan,
    evidence_text,
    focus_key,
    focus_plan_skills,
    overview_rows,
    selected_skills,
    step_deliverables,
    unplanned_skills,
)
from nextrole.tools.occupation import match_hits
from nextrole.ui import require_profile

NICE_TO_HAVE_TOP = 15
# A confirm older than this counts as finished (e.g. the run was stopped): the button works again.
# Safe: a second create finds the issue by its key instead of creating a duplicate.
ISSUE_PENDING_S = config.TOOL_TIMEOUT_S + 5
PLAN_STEP = "create_learning_plan"
STATUS_ICONS = {"done": "✅", "failed": "⚠️", "not run": "⏸️"}
# Full plan in another language: "Translated name (ESCO name)"
_ESCO_IN_BRACKETS = re.compile(r"\(([^()]+)\)\s*$")
MISSING_SELECT_KEY = "missing_select"
VOTES_SELECT_KEY = "votes_select"  # + version: a new key clears the chart selection
VOTES_PARAM = "occupation"  # name of the Altair point selection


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


def plan_key(
    cv_text: str, target_role: str, language: str, focus: tuple[str, ...] = (), compared: str | None = None
) -> tuple:
    """plan_cache key; focus = sorted selected skills, () = full plan.

    compared = occupation selected in the votes chart (None = the matched occupation, key without it).
    """
    key = (cv_text, target_role, language, focus)
    return (*key, compared) if compared else key


def get_plan(
    analysis: AnalysisResult, cv_text: str, language: str, status, focus: tuple[str, ...] = (),
    compared: str | None = None,
) -> LearningPlan | dict:
    """Create the learning plan once per (cv_text, target_role, language, focus, compared occupation).

    Returns the plan, or the error result of resilience.call_tool (not cached, so a retry runs it again).
    """
    cache = st.session_state.setdefault("plan_cache", {})
    key = plan_key(cv_text, analysis.target_role, language, focus, compared)
    if key in cache:
        st.write(f"✅ {PLAN_STEP} (saved)")
        return cache[key]

    status.update(label="Creating learning plan...")
    start = perf_counter()
    plan = call_tool(
        PLAN_STEP, create_learning_plan, analysis, language,
        run_config={"callbacks": [st.session_state["usage"]]}, focus_skills=focus,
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


def request_plan(focus: tuple[str, ...], compared: str | None = None) -> None:
    # Button callback: the next script run creates (or loads) the plan for these skills; () = full plan.
    # compared: the skills are from the gap of this occupation (votes chart), None = matched occupation
    st.session_state["plan_request"] = (focus, compared)


def back_to_matched() -> None:
    # Button callback: a new chart key = no selected bar -> the matched occupation's gap is shown again
    st.session_state["votes_chart_version"] = st.session_state.get("votes_chart_version", 0) + 1


def missing_table(missing: list[str], compared: str | None) -> list[str]:
    """The "Missing" table with row selection. Returns the selected skills.

    One selection per shown occupation: row numbers of one gap would pick other skills in another.
    """
    st.markdown(f"**Missing** ({len(missing)})")
    st.caption("Select skills to focus your plan on")
    event = st.dataframe(
        pd.DataFrame({"Skill": missing}), hide_index=True, width="stretch",
        on_select="rerun", selection_mode="multi-row",
        key=f"{MISSING_SELECT_KEY}:{compared}" if compared else MISSING_SELECT_KEY,
    )
    return selected_skills(missing, event.selection.rows)


def compared_analysis(analysis: AnalysisResult, occupation: str) -> AnalysisResult | None:
    """Gap for an occupation clicked in the votes chart; once per occupation (session cache). None on error."""
    cache = st.session_state.setdefault("occupation_cache", {})
    if occupation not in cache:
        try:
            cache[occupation] = compare_occupation(analysis, occupation)
        except (ValueError, OSError) as e:
            log_event("error", step="compare_occupation", error=type(e).__name__)
            st.warning(f"Could not load the skills of {occupation}: {e}")
            return None
    return cache[occupation]


def plan_analysis(analysis: AnalysisResult) -> AnalysisResult:
    """The analysis the shown plan was made for: matched occupation, or one selected in the votes chart."""
    occupation = st.session_state.get("plan_occupation")
    if not occupation or occupation == analysis.occupation.occupation:
        return analysis
    return st.session_state.get("occupation_cache", {}).get(occupation, analysis)


def focus_controls(
    analysis: AnalysisResult, plan: LearningPlan, selected: list[str], stale: bool, compared: str | None
) -> None:
    """Buttons to focus the plan on the selected skills or go back to the full plan, and a failed update.

    analysis: the one the plan was made for; selected and compared: the gap shown above.
    """
    focus = st.session_state.get("plan_focus", ())
    if focus:
        planned = focus_plan_skills(analysis, focus)
        st.caption(f"Focused on {len(planned)} selected skills: " + ", ".join(planned))
        # The LLM can leave out a skill; the extra steps it adds are already dropped
        left_out = unplanned_skills(plan, planned)
        if left_out:
            st.warning("The plan has no step for these selected skills: " + ", ".join(left_out))
    if len(selected) > MAX_FOCUS_SKILLS:
        # selected is in table order = gap priority order
        st.caption(
            f"{len(selected)} skills selected: only the first {MAX_FOCUS_SKILLS} (gap priority order) are planned: "
            + ", ".join(selected[:MAX_FOCUS_SKILLS])
        )
    cols = st.columns(2)
    cols[0].button(
        "Update plan for selected skills", on_click=request_plan, args=(focus_key(selected), compared),
        disabled=not selected or stale, icon="🎯",
        help="Run 'Analyze my profile' first: your profile, language or model changed." if stale else None,
    )
    cols[1].button("Reset to full plan", on_click=request_plan, args=((),), disabled=not focus or stale)

    error, failed = st.session_state.get("plan_error"), st.session_state.get("plan_error_request")
    if error and failed is not None:
        st.warning(f"The plan could not be updated ({error['reason']}). The plan below is unchanged.")
        if error["retryable"]:
            st.button("Retry plan update", on_click=request_plan, args=failed, icon="🔁")
        else:
            st.info("This update fails again with the same input. Please select other skills.")


def not_planned(missing: list[str], plan: LearningPlan) -> list[str]:
    """Missing skills without a step in a full plan (gap order). A step counts by its whole name or, when
    translated, by the ESCO name in brackets (unplanned_skills only matches the exact name of a focused plan)."""
    names = set()
    for step in plan.steps:
        names.add(step.skill.strip().casefold())
        if match := _ESCO_IN_BRACKETS.search(step.skill):
            names.add(match.group(1).strip().casefold())
    return [s for s in missing if s.strip().casefold() not in names]


def coverage_caption(missing: list[str], plan: LearningPlan) -> str | None:
    """Full plan with fewer steps than missing skills: which ones are not planned. None if all are planned."""
    left_out = not_planned(missing, plan)
    if not left_out:
        return None
    return (
        f"This plan covers {len(missing) - len(left_out)} of {len(missing)} missing skills "
        f"(max. {MAX_FOCUS_SKILLS} steps). Not planned: {', '.join(left_out)}. "
        "Select them in the Missing table to plan them."
    )


def votes_chart(votes: dict[str, int]) -> str | None:
    """Horizontal bars, largest first: which occupations the role search matched. Returns the clicked occupation."""
    df = pd.DataFrame({"Occupation": list(votes), "Search hits": list(votes.values())})
    pick = alt.selection_point(name=VOTES_PARAM, fields=["Occupation"])
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadiusEnd=4, cursor="pointer")
        .encode(
            x=alt.X("Search hits:Q", axis=alt.Axis(tickMinStep=1)),
            y=alt.Y("Occupation:N", sort="-x", title=None),
            # No click yet: all bars full; after a click the other bars fade
            opacity=alt.condition(pick, alt.value(1.0), alt.value(0.4)),
            tooltip=["Occupation", "Search hits"],
        )
        .add_params(pick)
    )
    key = f"{VOTES_SELECT_KEY}_{st.session_state.get('votes_chart_version', 0)}"
    event = st.altair_chart(chart, width="stretch", on_select="rerun", key=key)
    # Dict access: the app returns an attribute dict, AppTest (state set via session_state) a plain dict
    selection = (event or {}).get("selection") or {}
    points = selection.get(VOTES_PARAM) if isinstance(selection, dict) else None
    if not isinstance(points, list):  # {} or missing when nothing is selected
        return None
    return next((p.get("Occupation") for p in points if isinstance(p, dict) and p.get("Occupation")), None)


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
    added = st.session_state.get("context7_added", {}).pop(key, None)
    if added:
        st.success(f"Added '{added}' to Resources above.")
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
        labels = library_labels(proposal.candidates)
        chosen = by_id[st.radio(
            f"Context7 libraries for **{proposal.library_name}**",
            list(labels),
            # No URL: in a radio label it looks like a link but only selects the option
            format_func=labels.get,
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
            # context7.plain_text already cut it hard at CONTEXT7_SNIPPET_CHARS: one char less marks such a
            # cut text as shortened, so it ends at a whole word with "…"
            st.text(shorten_preview(docs.snippet, config.CONTEXT7_SNIPPET_CHARS - 1)[0])

        title = st.text_input(
            "Link text", value=f"{chosen.title} docs", key=f"c7_title_{key}_{chosen.library_id}"
        )
        if st.button("Add to plan", key=f"c7_add_{key}"):
            resource = {"title": title.strip() or chosen.title, "url": chosen.url, "library": chosen.title}
            if add_resource(step, resource):
                # Close the panel; the next run shows the new resource above and a short confirmation
                proposals.pop(key, None)
                st.session_state.setdefault("context7_added", {})[key] = resource["title"]
                st.rerun()
            st.info("This resource is already in the plan.")


def issue_skill(step: PlanStep, analysis: AnalysisResult) -> str:
    """ESCO name of the step's skill from the skill gap; the chat drafts use the same matching (same key)."""
    return github_issues.esco_skill(step.skill, [*analysis.gap.missing, *analysis.gap.optional_missing])


def issue_key(step: PlanStep, made_for: AnalysisResult) -> str:
    """Same user, target role and skill -> same issue key, also for a regenerated plan or in a later session."""
    return github_issues.idempotency_key(
        user_hash(current_user_id()), made_for.target_role, issue_skill(step, made_for)
    )


def issue_pending(key: str) -> bool:
    """True while a confirmed create of this issue is running (double-click guard)."""
    started = st.session_state.get("github_pending", {}).get(key)
    return started is not None and time.time() - started < ISSUE_PENDING_S


def open_issue_preview(key: str) -> None:
    # Button callback: show the editable preview; no API call yet
    st.session_state.setdefault("github_previews", set()).add(key)


def cancel_issue(key: str) -> None:
    st.session_state.setdefault("github_previews", set()).discard(key)
    st.session_state.get("github_errors", {}).pop(key, None)


def confirm_issue(key: str) -> None:
    # Form callback. A second click while the first create runs (or after it finished) is ignored
    if issue_pending(key) or key in st.session_state.get("github_issues", {}):
        return
    st.session_state.setdefault("github_pending", {})[key] = time.time()


def finish_issue(key: str, result: github_issues.GitHubIssue | dict) -> None:
    """Store the result in the session (before any further UI call, so a stopped run loses nothing)."""
    st.session_state.get("github_pending", {}).pop(key, None)
    errors = st.session_state.setdefault("github_errors", {})
    if is_tool_error(result):
        errors[key] = result  # the preview stays open: the user can fix the text or retry
        return
    errors.pop(key, None)
    st.session_state.setdefault("github_issues", {})[key] = result.model_dump()
    st.session_state.setdefault("github_notices", {})[key] = result.created
    st.session_state.setdefault("github_previews", set()).discard(key)


def step_issue(step: PlanStep, made_for: AnalysisResult, first_step: dict[str, int], number: int) -> None:
    """Create a GitHub issue for this step: preview (editable) -> confirm -> issue link. Never twice."""
    key = issue_key(step, made_for)
    # One issue per skill: a repeated skill (the LLM can plan it twice) shares the issue of its first step;
    # this also keeps the widget keys (built from the issue key) unique on the page
    if key in first_step:
        st.caption(f"Same skill as step {first_step[key]}: its GitHub issue covers this step too.")
        return
    first_step[key] = number
    issue = st.session_state.get("github_issues", {}).get(key)
    if issue is not None:
        created = st.session_state.get("github_notices", {}).pop(key, None)
        link = f"[#{issue['number']} {issue['title']}]({issue['url']})"
        if created is True:
            st.success(f"GitHub issue created: {link}")
        elif created is False:
            st.info(f"Already exists: {link} (nothing new was created)")
        st.link_button("Open issue", issue["url"], icon="🔗")
        return

    previews = st.session_state.setdefault("github_previews", set())
    configured = github_issues.is_configured()
    st.button(
        "Create GitHub issue", key=f"gh_create_{key}", on_click=open_issue_preview, args=(key,),
        disabled=not configured or key in previews,
        help=None if configured else "Set GITHUB_TOKEN and GITHUB_REPO in .env to create issues.",
    )
    if key not in previews or not configured:
        return

    pending = issue_pending(key)
    with st.form(f"gh_form_{key}"):
        st.markdown("**Preview** (nothing is sent before you confirm)")
        st.text_input("Title", value=github_issues.issue_title(step), key=f"gh_title_{key}")
        st.text_area(
            "Body (Markdown)", height=280, key=f"gh_body_{key}",
            value=github_issues.issue_body(step, made_for.target_role, made_for.occupation.occupation),
        )
        cols = st.columns(2)
        cols[0].form_submit_button(
            "Confirm & create", type="primary", on_click=confirm_issue, args=(key,), disabled=pending
        )
        cols[1].form_submit_button("Cancel", on_click=cancel_issue, args=(key,), disabled=pending)

    if not pending:
        error = st.session_state.get("github_errors", {}).get(key)
        if error:
            st.error(f"Could not create the issue: {github_issues.error_message(error)}")
            if not error["retryable"]:
                st.caption("Retrying will not help until the GitHub settings or the text are fixed.")
        return

    title = st.session_state[f"gh_title_{key}"].strip() or github_issues.issue_title(step)
    body = st.session_state[f"gh_body_{key}"]
    with st.spinner("Creating GitHub issue..."):
        result = github_issues.create_issue_safely(title, body, key)
    finish_issue(key, result)
    st.rerun()  # show the link (or the error) with the buttons enabled again


def show_results(analysis: AnalysisResult, plan: LearningPlan, stale: bool) -> None:
    matched = analysis.occupation
    st.subheader(f"Matched occupation: {matched.occupation}")
    st.caption(f"Based on {matched.ad_count} job ads for the role '{analysis.target_role}'.")
    if matched.match_score < 0.5:
        st.warning("The occupation match is uncertain. Try a more specific target role.")

    # The chart comes first: a clicked bar decides which gap the metrics and tables below show
    st.markdown("**Occupation votes** (search hits per occupation)")
    st.caption("Click a bar to compare your skills with another occupation")
    clicked = votes_chart(matched.votes)
    shown = analysis
    if clicked and clicked != matched.occupation:
        shown = compared_analysis(analysis, clicked) or analysis
    compared = shown.occupation.occupation if shown is not analysis else None
    if compared:
        st.subheader(f"Compared with: {compared} (selected)")
        st.caption(
            f"Based on {shown.occupation.ad_count} job ads for this occupation. Skills the coverage check "
            "counted for the matched occupation still count; no LLM call."
        )
        st.button("Back to matched occupation", on_click=back_to_matched, icon="↩️")

    gap = shown.gap
    cols = st.columns(4)
    cols[0].metric("Occupation match", f"{shown.occupation.match_score:.0%}", help=match_hits(shown.occupation))
    cols[1].metric("Skills you have", len(gap.have))
    cols[2].metric("Missing (required)", len(gap.missing))
    cols[3].metric("Missing (nice to have)", len(gap.optional_missing))

    cols = st.columns(3)
    with cols[0]:
        skill_table("Have", gap.have)
    with cols[1]:
        selected = missing_table(gap.missing, compared)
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
    # A click in the chart never changes the plan: it stays for the occupation it was made for
    made_for = plan_analysis(analysis)
    st.caption(f"Plan for: {made_for.occupation.occupation}" + (
        " (matched occupation)" if made_for is analysis else " (selected in the chart)"
    ))
    focus_controls(made_for, plan, selected, stale, compared)
    st.write(plan.summary)
    # Focused plans have their own captions (focus_controls); a full plan is for the matched occupation
    caption = None if st.session_state.get("plan_focus") else coverage_caption(made_for.gap.missing, plan)
    if caption:
        st.caption(caption)
    st.dataframe(pd.DataFrame(overview_rows(plan)), hide_index=True, width="stretch")
    if not github_issues.is_configured():
        st.info("GitHub issues are off: set GITHUB_TOKEN and GITHUB_REPO in .env to create an issue per step.")
    first_issue_step: dict[str, int] = {}  # issue key -> number of the first step with that skill
    for i, step in enumerate(plan.steps, 1):
        with st.container(border=True):
            unit = "week" if step.duration_weeks == 1 else "weeks"
            st.markdown(f"**{i}. {step.skill}** · {step.duration_weeks} {unit}")
            st.markdown(f"**Why:** {step.why}")
            st.markdown(f"**Action:** {step.action}")
            deliverables = step_deliverables(step)
            if deliverables:
                st.markdown("**Deliverables:**\n" + "\n".join(f"- {item}" for item in deliverables))
            st.caption(f"Evidence: {evidence_text(step)}")
            step_resources(i, step)
            step_issue(step, made_for, first_issue_step, i)
    download_buttons(plan, made_for)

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
        plan_key(cv_text, role, language) not in st.session_state.get("plan_cache", {})
    )


def update_plan(focus: tuple[str, ...], compared: str | None = None) -> None:
    """Plan for the focus skills (() = full plan) of the matched occupation, or of the occupation compared in
    the votes chart; the same request is loaded from the cache."""
    analysis = st.session_state["analysis"]
    if compared:
        analysis = st.session_state.get("occupation_cache", {}).get(compared, analysis)
        compared = analysis.occupation.occupation if analysis is not st.session_state["analysis"] else None
    cv_text, _, language, _ = st.session_state["analysis_profile"]
    key = plan_key(cv_text, analysis.target_role, language, focus, compared)
    if key not in st.session_state.get("plan_cache", {}):
        ok, reason = check_request(
            st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time()
        )
        if not ok:
            st.warning(reason)
            return
    if st.session_state.get("plan_error_request") == (focus, compared):
        log_event("retry", step=PLAN_STEP, trigger="user", from_step=PLAN_STEP)
    with st.status("Updating learning plan...", expanded=True) as status:
        plan = get_plan(analysis, cv_text, language, status, focus, compared)
        failed = is_tool_error(plan)
        status.update(
            label="Plan update failed" if failed else "Done", state="error" if failed else "complete", expanded=False
        )
    if failed:
        # Not cached and the old plan stays: "Retry plan update" requests the same focus again
        st.session_state["plan_error"] = plan
        st.session_state["plan_error_request"] = (focus, compared)
        return
    st.session_state["learning_plan"] = plan
    st.session_state["plan_focus"] = focus
    st.session_state["plan_occupation"] = analysis.occupation.occupation
    st.session_state["plan_error"] = None
    st.session_state["plan_error_request"] = None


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
    st.session_state["plan_error_request"] = None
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
            # A new analysis starts with the full plan of the matched occupation, no selected bar or rows
            # (old row numbers would select other skills) and no gaps of other occupations
            st.session_state["plan_focus"] = ()
            st.session_state["plan_occupation"] = progress.occupation.occupation
            for key in [k for k in st.session_state if str(k).startswith(MISSING_SELECT_KEY)]:
                del st.session_state[key]
            st.session_state.pop("occupation_cache", None)
            back_to_matched()
            st.session_state["analysis_profile"] = profile_key
        elif is_tool_error(plan):
            st.session_state["plan_error"] = plan

# Focus or reset button clicked (callback): update the shown plan before the page is drawn
plan_request = st.session_state.pop("plan_request", None)
if plan_request is not None and not run_now and "analysis" in st.session_state:
    update_plan(*plan_request)

# Last run for this profile incomplete: step list + retry instead of (old or partial) results
progress = (
    st.session_state.get("analysis_cache", {}).get(profile_key[:2])
    if st.session_state.get("analysis_run") == profile_key else None
)
plan_error = st.session_state.get("plan_error")
has_plan = plan_key(*profile_key[:3]) in st.session_state.get("plan_cache", {})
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
    stale = st.session_state.get("analysis_profile") != profile_key
    if stale:
        st.warning("Your profile, language or model changed. Click 'Analyze my profile' to update.")
    show_results(st.session_state["analysis"], st.session_state["learning_plan"], stale)
