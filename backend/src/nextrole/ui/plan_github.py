"""Skill gap & plan page, GitHub part: one issue per plan step (preview -> confirm -> link)."""
import time

import streamlit as st

from nextrole import config
from nextrole.analysis import AnalysisResult
from nextrole.integrations import github_issues
from nextrole.monitoring import user_hash
from nextrole.resilience import is_tool_error
from nextrole.runtime import current_user_id
from nextrole.tools.learning_plan import PlanStep

# A confirm older than this counts as finished (e.g. the run was stopped): the button works again.
# Safe: a second create finds the issue by its key instead of creating a duplicate.
ISSUE_PENDING_S = config.TOOL_TIMEOUT_S + 5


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
