"""Chat page: talk to the career coach agent about the saved profile."""
import time
import uuid
from datetime import date

import streamlit as st

from nextrole import config, users
from nextrole.agent import run_chat_stream
from nextrole.export import chat_to_json, chat_to_markdown
from nextrole.guard import check_user_input
from nextrole.integrations import github_issues
from nextrole.limits import check_request
from nextrole.monitoring import log_event, user_hash
from nextrole.prompts import applied_preferences
from nextrole.resilience import is_tool_error
from nextrole.runtime import current_user_id
from nextrole.text_utils import shorten_preview
from nextrole.tools.job_ad import is_job_ad_message
from nextrole.ui import EXAMPLE_QUESTIONS, require_profile
from nextrole.ui.file_text import (
    job_ad_message,
    read_uploaded_text,
    split_job_ad_message,
)
from nextrole.ui.tool_summary import (
    error_preview,
    is_error_text,
    result_display,
    summarize_tool_result,
)

SNIPPET_CHARS = 300
SOURCE_TOOLS = {"search_job_postings", "search_knowledge"}
ISSUE_TOOL = "propose_github_issue"
# Vector search returns a Chroma distance, hybrid search an RRF score
SCORE_LABELS = {"vector": "distance (lower = closer)", "hybrid": "relevance score (higher = better)"}
# A confirm older than this counts as finished (e.g. the run was stopped): the button works again.
# Safe: a second create finds the issue by its key instead of creating a duplicate.
ISSUE_PENDING_S = config.TOOL_TIMEOUT_S + 5


def build_agent_messages(history: list[dict]) -> list[dict]:
    """History for the agent; the first user message gets the profile as prefix."""
    messages = [{"role": m["role"], "content": m["content"]} for m in history]
    prefix = (
        f"Target role: {st.session_state['target_role']}\n\n"
        f"My CV:\n{st.session_state['cv_text']}\n\n"
        "Question: "
    )
    first_user = next(m for m in messages if m["role"] == "user")
    first_user["content"] = prefix + first_user["content"]
    return messages


def score_kind(tool: str) -> str:
    """"hybrid" or "vector": the search behind a search tool (search_knowledge and search_job_postings
    have separate config switches)."""
    hybrid = config.USE_HYBRID_FOR_KNOWLEDGE if tool == "search_knowledge" else config.USE_HYBRID_FOR_ANALYSIS
    return "hybrid" if hybrid else "vector"


def collect_sources(tool_calls: list[dict]) -> list[dict]:
    """Job ads from the search tools, one entry per ad (ad_id for JobSet, url for live ads)."""
    sources: dict[int | str, dict] = {}
    for call in tool_calls:
        result = call["result"]
        if call["name"] not in SOURCE_TOOLS or not isinstance(result, dict):
            continue
        kind = score_kind(call["name"])
        for hit in result.get("hits", []):
            # search_job_postings has "snippet", search_knowledge has "content"
            text = hit.get("snippet") or hit.get("content", "")
            snippet, shortened = shorten_preview(text, SNIPPET_CHARS)
            key = hit.get("url") if hit.get("source") == "Arbeitnow" else hit["ad_id"]
            sources.setdefault(key, {
                "ad_id": hit.get("ad_id"),
                "source": hit.get("source", "JobSet"),
                "url": hit.get("url"),
                "title": hit.get("title"),
                "esco_label": hit.get("esco_label"),
                "score": hit["score"],
                "score_kind": kind,
                "snippet": snippet,
                "shortened": shortened,
                "text": text,
            })
    return list(sources.values())


def usage_caption(usage: dict | None) -> None:
    if usage:
        tokens = usage["input_tokens"] + usage["output_tokens"]
        st.caption(f"{tokens:,} tokens · ${usage['cost']:.4f}")


def preferences_caption(applied: dict[str, str] | None) -> None:
    if applied:
        st.caption("Applied preferences: " + ", ".join(f"{k} = {v}" for k, v in applied.items()))
    else:
        st.caption("No saved preferences")


def usage_diff(before: dict, after: dict) -> dict:
    """Tokens and cost of one answer = tracker totals after minus before."""
    return {key: after[key] - before[key] for key in ("input_tokens", "output_tokens", "cost")}


def failed_tools(tool_calls: list[dict]) -> list[dict]:
    """Error results of the tools of one answer: {"tool", "reason", "retryable"}."""
    return [call["result"] for call in tool_calls if is_tool_error(call["result"])]


def model_label(model_id: str) -> str:
    return next((label for label, mid in config.AVAILABLE_MODELS.items() if mid == model_id), model_id)


def show_recovery(message: dict, index: int, retry_slot=None) -> bool:
    """Fallback caption and incomplete-answer warnings under an answer. True if Retry was clicked.

    retry_slot (st.empty(), newest answer only): place for the Retry button, cleared when a new question is sent.
    """
    if message.get("fallback_models"):
        st.caption("Answered with fallback model " + ", ".join(map(model_label, message["fallback_models"])))
    failed = failed_tools(message.get("tool_calls", []))
    for error in failed:
        st.warning(f"⚠️ Incomplete: {error['tool']} failed ({error['reason']})")
    # Only the newest answer can be retried (re-sends its question; the history stays)
    return bool(failed) and retry_slot is not None and retry_slot.button("Retry", key=f"retry_{index}", icon="🔁")


def show_details(tool_calls: list[dict]) -> None:
    """Expanders below an answer: tool calls and sources."""
    if not tool_calls:
        return
    with st.expander("Tool calls"):
        for i, call in enumerate(tool_calls, 1):
            st.markdown(f"**{i}. {call['name']}**")
            st.markdown(summarize_tool_result(call["name"], call["result"]))
            st.caption("Args")
            st.json(call["args"], expanded=False)
            st.caption("Result")
            # Error strings (e.g. "Error invoking tool ...") are not JSON: st.json would fail on them
            display = result_display(call["result"])
            if display == "json":
                st.json(call["result"], expanded=False)
            elif display == "error":
                preview, shortened = error_preview(call["result"])
                st.error(preview)
                if shortened:
                    with st.expander("Show full error"):
                        st.text(call["result"])
            else:
                st.text(call["result"])
    sources = collect_sources(tool_calls)
    if sources:
        with st.expander("Sources"):
            for s in sources:
                name = f"[{s['title']}]({s['url']})" if s["source"] == "Arbeitnow" else f"Ad {s['ad_id']}"
                # A live ad shows an occupation only if one was assigned
                label = f" · {s['esco_label']}" if s["esco_label"] else ""
                st.markdown(f"**{s['source']}** · {name}{label} · {SCORE_LABELS[s['score_kind']]} {s['score']:.3f}")
                st.caption(s["snippet"])
                if s["shortened"]:
                    with st.expander("Show full text"):
                        st.caption(s["text"])


def show_user_message(content: str) -> None:
    """A user message; an uploaded job ad goes into an expander below the question."""
    question, file_name, ad_text = split_job_ad_message(content)
    st.markdown(question)
    if ad_text is not None:
        with st.expander(f"Job ad ({file_name})"):
            st.text(ad_text)


def issue_context() -> github_issues.IssueContext:
    """Target role and the learning plan of the Skill gap & plan page, if that plan is for this target role."""
    role = st.session_state["target_role"]
    analysis = st.session_state.get("analysis")
    plan = st.session_state.get("learning_plan")
    # Duck-typed: a plan cached before a code reload (old class) still counts; no plan or a failed run is None
    if getattr(plan, "steps", None) is None or analysis is None or (
        analysis.target_role.strip().lower() != role.strip().lower()
    ):
        return github_issues.IssueContext(target_role=role)
    # The analysis the plan was made for, as on the plan page: matched occupation or one selected in the chart
    occupation = st.session_state.get("plan_occupation")
    if occupation and occupation != analysis.occupation.occupation:
        analysis = st.session_state.get("occupation_cache", {}).get(occupation, analysis)
    return github_issues.IssueContext(
        target_role=analysis.target_role,
        occupation=analysis.occupation.occupation,
        steps=tuple(plan.steps),
        gap_skills=(*analysis.gap.missing, *analysis.gap.optional_missing),
    )


def issue_proposals(tool_calls: list[dict], target_role: str) -> list[dict]:
    """Drafts of propose_github_issue in one answer, one per issue key; "id" names the preview form.

    Key = user + target role + skill, the same as for the issue of this skill on the plan page.
    """
    proposals: dict[str, dict] = {}
    for call in tool_calls:
        draft = call["result"]
        if call["name"] != ISSUE_TOOL or not isinstance(draft, dict) or is_tool_error(draft):
            continue
        key = github_issues.idempotency_key(user_hash(current_user_id()), target_role, draft["skill"])
        proposals.setdefault(key, {**draft, "key": key, "id": uuid.uuid4().hex[:12]})
    return list(proposals.values())


def issue_pending(key: str) -> dict | None:
    """{"id", "started"} while a confirmed create of this issue runs (double-click guard), else None."""
    entry = st.session_state.get("chat_issue_pending", {}).get(key)
    return entry if entry is not None and time.time() - entry["started"] < ISSUE_PENDING_S else None


def confirm_issue(proposal_id: str, key: str) -> None:
    # Form callback. A second click while a create of this issue runs (or after it finished) is ignored
    if issue_pending(key) or proposal_id in st.session_state.get("chat_issues", {}):
        return
    st.session_state.setdefault("chat_issue_pending", {})[key] = {"id": proposal_id, "started": time.time()}


def cancel_issue(proposal_id: str) -> None:
    st.session_state.setdefault("chat_issue_cancelled", set()).add(proposal_id)
    st.session_state.get("chat_issue_errors", {}).pop(proposal_id, None)


def finish_issue(proposal: dict, result: github_issues.GitHubIssue | dict) -> None:
    """Store the result in the session (before any further UI call, so a stopped run loses nothing)."""
    st.session_state.get("chat_issue_pending", {}).pop(proposal["key"], None)
    errors = st.session_state.setdefault("chat_issue_errors", {})
    if is_tool_error(result):
        errors[proposal["id"]] = result  # the preview stays open: the user can fix the text or retry
        return
    errors.pop(proposal["id"], None)
    st.session_state.setdefault("chat_issues", {})[proposal["id"]] = result.model_dump()


def show_issue_proposal(proposal: dict) -> None:
    """Issue drafted by the agent: preview (editable) -> confirm -> issue link. Nothing is sent before the confirm.

    The draft is part of the answer in the history, its state is in the session (by proposal id),
    so the form stays through reruns and a chat retry.
    """
    proposal_id, key = proposal["id"], proposal["key"]
    issue = st.session_state.get("chat_issues", {}).get(proposal_id)
    if issue is not None:
        link = f"[#{issue['number']} {issue['title']}]({issue['url']})"
        if issue["created"]:
            st.success(f"GitHub issue created: {link}")
        else:
            st.info(f"Already exists: {link} (nothing new was created)")
        return
    if proposal_id in st.session_state.get("chat_issue_cancelled", set()):
        st.caption(f"GitHub issue for {proposal['skill']} cancelled.")
        return

    configured = github_issues.is_configured()
    pending = issue_pending(key)
    with st.form(f"chat_gh_form_{proposal_id}"):
        st.markdown("**GitHub issue preview** (nothing is sent before you confirm)")
        st.text_input("Title", value=proposal["title"], key=f"chat_gh_title_{proposal_id}")
        st.text_area("Body (Markdown)", value=proposal["body"], height=280, key=f"chat_gh_body_{proposal_id}")
        cols = st.columns(2)
        cols[0].form_submit_button(
            "Confirm & create", type="primary", on_click=confirm_issue, args=(proposal_id, key),
            disabled=not configured or pending is not None,
        )
        cols[1].form_submit_button("Cancel", on_click=cancel_issue, args=(proposal_id,), disabled=pending is not None)
    if not configured:
        st.info("GitHub issues are off: set GITHUB_TOKEN and GITHUB_REPO in .env to create this issue.")
        return

    # Only the form whose confirm started the create runs it; another draft of the same issue waits
    if pending is None or pending["id"] != proposal_id:
        error = st.session_state.get("chat_issue_errors", {}).get(proposal_id)
        if error:
            st.error(f"Could not create the issue: {github_issues.error_message(error)}")
            if not error["retryable"]:
                st.caption("Retrying will not help until the GitHub settings or the text are fixed.")
        return

    title = st.session_state[f"chat_gh_title_{proposal_id}"].strip() or proposal["title"]
    body = st.session_state[f"chat_gh_body_{proposal_id}"]
    with st.spinner("Creating GitHub issue..."):
        result = github_issues.create_issue_safely(title, body, key)
    finish_issue(proposal, result)
    st.rerun()  # show the link (or the error) with the buttons enabled again


def show_issue_proposals(message: dict) -> None:
    for proposal in message.get("issue_proposals", []):
        show_issue_proposal(proposal)


st.title("Chat")

require_profile()

if "messages" not in st.session_state:
    st.session_state["messages"] = []

with st.sidebar:
    if st.button("Clear chat"):
        st.session_state["messages"] = []

st.caption(f"Target role: {st.session_state['target_role']}")

# Show the history (without the CV prefix)
retry_question = None
retry_slot = None
history = st.session_state["messages"]
for index, message in enumerate(history):
    with st.chat_message(message["role"]):
        if message["role"] == "user":
            show_user_message(message["content"])
        else:
            st.markdown(message["content"])
        usage_caption(message.get("usage"))
        if message["role"] == "assistant":
            preferences_caption(message.get("preferences"))
            if index == len(history) - 1:
                retry_slot = st.empty()
            if show_recovery(message, index, retry_slot if index == len(history) - 1 else None):
                # Same question as the user message before this answer
                retry_question = next(m["content"] for m in reversed(history[:index]) if m["role"] == "user")
                log_event("retry", step="chat", trigger="user",
                          tools=[e["tool"] for e in failed_tools(message["tool_calls"])])
            show_issue_proposals(message)
        show_details(message.get("tool_calls", []))

# Example questions while the chat is empty; a click sends the question
examples = st.empty()
clicked = None
if not st.session_state["messages"]:
    with examples.container():
        st.markdown("**Try one of these:**")
        for col, example in zip(st.columns(len(EXAMPLE_QUESTIONS)), EXAMPLE_QUESTIONS):
            if col.button(example, width="stretch"):
                clicked = example

# A job ad can be pasted or uploaded (PDF or TXT); its text goes into the user message
submitted = st.chat_input(
    "Ask about your career change, or paste / attach a job ad", accept_file=True, file_type=["pdf", "txt"]
)
question = None
upload_error = None
if submitted is not None:  # ChatInputValue is a mapping: test for None, not truthiness
    question = submitted.text
    if submitted.files:
        uploaded = submitted.files[0]
        try:
            question = job_ad_message(submitted.text, uploaded.name, read_uploaded_text(uploaded))
        except ValueError as e:
            upload_error, question = str(e), None
question = question or clicked or retry_question
# Chat limit = job ad limit, so a pasted or uploaded job ad (plus a question) fits; the guard check stays
guard = check_user_input(question, max_chars=config.MAX_AD_CHARS) if question else None
limit_ok, limit_reason = (
    check_request(st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time())
    if guard and guard.ok
    else (True, None)
)
if upload_error:
    st.warning(upload_error)
elif guard and not guard.ok:
    # Rejected input is not added to the history and never reaches the LLM
    st.warning(guard.reason)
elif not limit_ok:
    st.warning(limit_reason)
elif question:
    examples.empty()
    if retry_slot is not None:
        retry_slot.empty()  # the old answer is no longer the newest
    history = st.session_state["messages"]
    history.append({"role": "user", "content": question})
    with st.chat_message("user"):
        show_user_message(question)

    with st.chat_message("assistant"):
        answer = ""
        tool_calls: list[dict] = []
        fallback_models: list[str] = []
        tracker = st.session_state["usage"]
        before = tracker.totals()
        try:
            with st.status("Thinking...", expanded=True) as status:
                user_id = st.session_state.get("user_id")
                # Read every turn, so a preference saved in the last answer applies now
                preferences = users.get_memories(user_id) if user_id else None
                context = issue_context()
                events = run_chat_stream(
                    build_agent_messages(history),
                    st.session_state["language"],
                    run_config={"callbacks": [tracker]},
                    preferences=preferences,
                    issue_context=context,
                    # Job ad in the question (upload or long paste): job-ad tools only for this turn
                    job_ad=is_job_ad_message(question),
                )
                # One line per tool call (by call id), updated in place when its result arrives.
                # Kept out of tool_calls: that list goes into the history, widgets must not.
                tool_lines = {}
                for event in events:
                    if event["type"] == "tool_start":
                        # Show each step live while the agent works
                        tool_lines[event["id"]] = st.empty()
                        tool_lines[event["id"]].markdown(f"Calling `{event['name']}` ...")
                        status.update(label=f"Calling {event['name']} ...")
                        tool_calls.append(
                            {"id": event["id"], "name": event["name"], "args": event["args"], "result": None}
                        )
                    elif event["type"] == "tool_result":
                        for call in tool_calls:
                            if call["id"] == event["id"]:
                                call["result"] = event["result"]
                        if line := tool_lines.get(event["id"]):
                            if is_tool_error(event["result"]) or is_error_text(event["result"]):
                                line.markdown(f"✗ `{event['name']}` failed")
                            else:
                                line.markdown(f"✓ `{event['name']}` done")
                        # Next "Calling ..." replaces this if another tool starts
                        status.update(label="Writing answer...")
                    elif event["type"] == "answer":
                        answer = event["text"]
                    elif event["type"] == "fallback":
                        fallback_models = event["models"]
                status.update(label="Done", state="complete", expanded=False)
        except (RuntimeError, ValueError) as e:
            # Keep the history so the user can try again
            log_event("error", step="chat", error=type(e).__name__)
            st.error(f"Sorry, something went wrong: {e}")
        else:
            usage = usage_diff(before, tracker.totals())
            applied = applied_preferences(preferences)
            message = {
                "role": "assistant", "content": answer, "tool_calls": tool_calls, "usage": usage, "preferences": applied,
                "fallback_models": fallback_models,
                "issue_proposals": issue_proposals(tool_calls, context.target_role),
            }
            st.markdown(answer)
            usage_caption(usage)
            preferences_caption(applied)
            history.append(message)
            show_recovery(message, len(history) - 1, st.empty())
            show_issue_proposals(message)
            show_details(tool_calls)
            saved = [c for c in tool_calls if c["name"] == "remember_preference"
                     and isinstance(c["result"], dict) and c["result"].get("saved")]
            if saved:
                st.caption("Saved to your memory: " + ", ".join(c["result"]["key"] for c in saved)
                           + " (see 'My memory').")
            if any(c["result"]["key"] == "language" for c in saved):
                # The language selectbox can only change before it is drawn -> next run
                st.session_state["apply_language"] = True
                st.caption("The new language applies from your next message.")

# Export at the end, so the newest answer is included
messages = st.session_state["messages"]
if messages:
    with st.sidebar:
        role = st.session_state["target_role"]
        day = date.today().isoformat()
        st.download_button(
            "Export chat (JSON)",
            chat_to_json(messages, role),
            file_name=f"nextrole-chat-{day}.json",
            mime="application/json",
            on_click="ignore",
        )
        st.download_button(
            "Export chat (Markdown)",
            chat_to_markdown(messages, role),
            file_name=f"nextrole-chat-{day}.md",
            mime="text/markdown",
            on_click="ignore",
        )
