"""One chat turn of a web user: what the Streamlit chat page does around the agent.

ui/chat.py cannot be imported without running the page, so the profile prefix, sources and
issue context are written here for the API.
"""
import uuid
from collections.abc import Callable
from typing import Any

from nextrole import config, learning_plans, profiles, users
from nextrole.agent import run_chat, run_chat_stream
from nextrole.chat_history import (
    AnswerUsage,
    IssueProposal,
    Message,
    Source,
    ToolCall,
)
from nextrole.integrations import github_issues
from nextrole.learning_plans import analysis_for
from nextrole.monitoring import UsageTracker, log_event, user_hash
from nextrole.prompts import applied_preferences
from nextrole.resilience import is_tool_error
from nextrole.text_utils import shorten_preview
from nextrole.tools.job_ad import is_job_ad_message
from nextrole.ui.tool_summary import (
    is_error_text,
    result_display,
    summarize_tool_result,
)

SNIPPET_CHARS = 300
SOURCE_TOOLS = {"search_job_postings", "search_knowledge"}
ISSUE_TOOL = "propose_github_issue"
SCORE_LABELS = {"vector": "distance (lower = closer)", "hybrid": "relevance score (higher = better)"}
REJECTED_CALL = "Error invoking tool: the arguments were rejected."


def is_ready(profile: profiles.Profile) -> bool:
    """The chat needs a target role and a stored CV or saved skills."""
    return bool(profile.target_role and (profile.cv_text or profile.skills))


def agent_messages(history: list[Message], question: str, profile: profiles.Profile) -> list[dict]:
    """History for the agent; the first user message gets the profile as prefix."""
    messages = [{"role": m.role, "content": m.content} for m in history]
    messages.append({"role": "user", "content": question})
    parts = [f"Target role: {profile.target_role}"]
    # The CV is only stored with the opt-in; the saved skills are always there
    if profile.cv_text:
        parts.append(f"My CV:\n{profile.cv_text}")
    if profile.skills:
        heading = "My confirmed skills" if profile.cv_text else "My CV (skill list)"
        parts.append(f"{heading}:\n{', '.join(profile.skills)}")
    first_user = next(m for m in messages if m["role"] == "user")
    first_user["content"] = "\n\n".join(parts) + f"\n\nQuestion: {first_user['content']}"
    return messages


def issue_context(user_id: int, role: str) -> github_issues.IssueContext:
    """Target role and the saved learning plan, if that plan is for this target role."""
    plain = github_issues.IssueContext(target_role=role)
    record = learning_plans.load(user_id)
    if record is None or record.plan is None or not record.progress.complete:
        return plain
    analysis = record.progress.result()
    if analysis.target_role.strip().lower() != role.strip().lower():
        return plain
    try:
        analysis = analysis_for(analysis, record.current.occupation)
    except (ValueError, OSError) as e:
        log_event("error", step="compare_occupation", error=type(e).__name__)
        return plain
    return github_issues.IssueContext(
        target_role=analysis.target_role,
        occupation=analysis.occupation.occupation,
        steps=tuple(record.plan.steps),
        gap_skills=(*analysis.gap.missing, *analysis.gap.optional_missing),
    )


def _safe_result(result: Any) -> Any:
    """Error details can quote arguments or provider messages: they are not sent or stored."""
    if is_tool_error(result):
        timeout = "(timeout)" in result.get("reason", "")
        return {**result, "reason": result["reason"] if timeout else "the tool failed"}
    return REJECTED_CALL if is_error_text(result) else result


def _tool_call(call: dict) -> ToolCall:
    result = _safe_result(call["result"])
    args = dict(call["args"])
    # The CV must not stay in the history: it is only stored with the opt-in on the profile page
    if "cv_text" in args:
        args["cv_text"] = "(your CV)"
    return ToolCall(
        name=call["name"],
        args=args,
        result=result,
        summary=summarize_tool_result(call["name"], result),
        display=result_display(result),
    )


def collect_sources(tool_calls: list[dict]) -> list[Source]:
    """Job ads from the search tools, one entry per ad (ad_id for JobSet, url for live ads)."""
    sources: dict[int | str, Source] = {}
    for call in tool_calls:
        result = call["result"]
        if call["name"] not in SOURCE_TOOLS or not isinstance(result, dict):
            continue
        hybrid = (config.USE_HYBRID_FOR_KNOWLEDGE if call["name"] == "search_knowledge"
                  else config.USE_HYBRID_FOR_ANALYSIS)
        for hit in result.get("hits", []):
            # search_job_postings has "snippet", search_knowledge has "content"
            text = hit.get("snippet") or hit.get("content", "")
            snippet, shortened = shorten_preview(text, SNIPPET_CHARS)
            key = hit.get("url") if hit.get("source") == "Arbeitnow" else hit["ad_id"]
            sources.setdefault(key, Source(
                ad_id=hit.get("ad_id"),
                source=hit.get("source", "JobSet"),
                url=hit.get("url"),
                title=hit.get("title"),
                esco_label=hit.get("esco_label"),
                score=hit["score"],
                score_label=SCORE_LABELS["hybrid" if hybrid else "vector"],
                snippet=snippet,
                shortened=shortened,
                text=text,
            ))
    return list(sources.values())


def issue_proposals(user_id: int, tool_calls: list[dict], target_role: str) -> list[IssueProposal]:
    """Drafts of propose_github_issue in one answer, one per issue key (same key as in Streamlit)."""
    proposals: dict[str, IssueProposal] = {}
    for call in tool_calls:
        draft = call["result"]
        if call["name"] != ISSUE_TOOL or not isinstance(draft, dict) or is_tool_error(draft):
            continue
        key = github_issues.idempotency_key(user_hash(user_id), target_role, draft["skill"])
        proposals.setdefault(key, IssueProposal(id=uuid.uuid4().hex[:12], key=key, **draft))
    return list(proposals.values())


def _model_label(model_id: str) -> str:
    return next((label for label, mid in config.AVAILABLE_MODELS.items() if mid == model_id), model_id)


OnTool = Callable[[str, str, str], None]  # (call id, tool name, "running" | "done" | "failed")


def _run_live(on_tool: OnTool, messages: list[dict], language: str, **options: Any) -> dict:
    """The result of run_chat, built from the stream; reports the start and end of each tool call."""
    calls: dict[str, dict] = {}
    text, fallback_models = "", []
    for event in run_chat_stream(messages, language, **options):
        if event["type"] == "tool_start":
            calls[event["id"]] = {"name": event["name"], "args": event["args"], "result": None}
            on_tool(event["id"], event["name"], "running")
        elif event["type"] == "tool_result":
            result = event["result"]
            calls[event["id"]]["result"] = result
            failed = is_tool_error(result) or is_error_text(result)
            on_tool(event["id"], event["name"], "failed" if failed else "done")
        elif event["type"] == "answer":
            text = event["text"]
        elif event["type"] == "fallback":
            fallback_models = event["models"]
    return {"answer": text, "tool_calls": list(calls.values()), "fallback_models": fallback_models}


def answer(
    user_id: int,
    history: list[Message],
    question: str,
    language: str,
    profile: profiles.Profile,
    tracker: UsageTracker,
    on_tool: OnTool | None = None,
) -> Message:
    """Run the agent. tracker must be new: its totals are the usage of this answer.

    on_tool: live progress of the tool calls.
    """
    # Read every turn, so a preference saved in the last answer applies now
    preferences = users.get_memories(user_id)
    context = issue_context(user_id, profile.target_role)
    messages = agent_messages(history, question, profile)
    options = {
        "run_config": {"callbacks": [tracker]},
        "preferences": preferences,
        "issue_context": context,
        "job_ad": is_job_ad_message(question),
    }
    if on_tool:
        turn = _run_live(on_tool, messages, language, **options)
    else:
        turn = run_chat(messages, language, **options)
    calls = turn["tool_calls"]
    totals = tracker.totals()
    return Message(
        role="assistant",
        content=turn["answer"],
        tool_calls=[_tool_call(c) for c in calls],
        sources=collect_sources(calls),
        usage=AnswerUsage(**{k: totals[k] for k in ("input_tokens", "output_tokens", "cost")}),
        preferences=applied_preferences(preferences),
        fallback_models=[_model_label(m) for m in sorted(set(turn["fallback_models"]))],
        issue_proposals=issue_proposals(user_id, calls, context.target_role),
        saved_preferences=[
            c["result"]["key"] for c in calls
            if c["name"] == "remember_preference" and isinstance(c["result"], dict) and c["result"].get("saved")
        ],
    )
