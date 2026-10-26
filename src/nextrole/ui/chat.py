"""Chat page: talk to the career coach agent about the saved profile."""
import time
from datetime import date

import streamlit as st

from nextrole import config, users
from nextrole.agent import run_chat_stream
from nextrole.export import chat_to_json, chat_to_markdown
from nextrole.guard import check_user_input
from nextrole.limits import check_request
from nextrole.monitoring import log_event
from nextrole.prompts import applied_preferences
from nextrole.resilience import is_tool_error
from nextrole.ui import EXAMPLE_QUESTIONS, require_profile

SNIPPET_CHARS = 300
SOURCE_TOOLS = {"search_job_postings", "search_knowledge"}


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


def collect_sources(tool_calls: list[dict]) -> list[dict]:
    """Job ads from the search tools, one entry per ad (ad_id for JobSet, url for live ads)."""
    sources: dict[int | str, dict] = {}
    for call in tool_calls:
        result = call["result"]
        if call["name"] not in SOURCE_TOOLS or not isinstance(result, dict):
            continue
        for hit in result.get("hits", []):
            # search_job_postings has "snippet", search_knowledge has "content"
            text = hit.get("snippet") or hit.get("content", "")
            key = hit.get("url") if hit.get("source") == "Arbeitnow" else hit["ad_id"]
            sources.setdefault(key, {
                "ad_id": hit.get("ad_id"),
                "source": hit.get("source", "JobSet"),
                "url": hit.get("url"),
                "title": hit.get("title"),
                "esco_label": hit["esco_label"],
                "score": hit["score"],
                "snippet": text[:SNIPPET_CHARS],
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
            st.caption("Args")
            st.json(call["args"], expanded=False)
            st.caption("Result")
            st.json(call["result"], expanded=False)
    sources = collect_sources(tool_calls)
    if sources:
        with st.expander("Sources"):
            for s in sources:
                name = f"[{s['title']}]({s['url']})" if s["source"] == "Arbeitnow" else f"Ad {s['ad_id']}"
                st.markdown(
                    f"**{s['source']}** · {name} · {s['esco_label']} · {config.SCORE_LABEL} {s['score']:.3f}"
                )
                st.caption(s["snippet"])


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

question = st.chat_input("Ask about your career change, e.g. 'What am I missing?'") or clicked or retry_question
guard = check_user_input(question) if question else None
limit_ok, limit_reason = (
    check_request(st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time())
    if guard and guard.ok
    else (True, None)
)
if guard and not guard.ok:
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
        st.markdown(question)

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
                events = run_chat_stream(
                    build_agent_messages(history),
                    st.session_state["language"],
                    run_config={"callbacks": [tracker]},
                    preferences=preferences,
                )
                for event in events:
                    if event["type"] == "tool_start":
                        # Show each step live while the agent works
                        st.write(f"Running {event['name']}...")
                        status.update(label=f"Running {event['name']}...")
                        tool_calls.append(
                            {"id": event["id"], "name": event["name"], "args": event["args"], "result": None}
                        )
                    elif event["type"] == "tool_result":
                        for call in tool_calls:
                            if call["id"] == event["id"]:
                                call["result"] = event["result"]
                        # Next "Running ..." replaces this if another tool starts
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
            }
            st.markdown(answer)
            usage_caption(usage)
            preferences_caption(applied)
            history.append(message)
            show_recovery(message, len(history) - 1, st.empty())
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
