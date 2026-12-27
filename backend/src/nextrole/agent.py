"""Career coach agent: wraps the NextRole tools for a LangChain v1 agent."""
import functools
import json
from collections.abc import Callable, Iterator
from contextvars import ContextVar

import openai
from langchain.agents import create_agent
from langchain.agents.middleware import ModelRequest, ModelResponse, wrap_model_call
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import tool
from pydantic import BaseModel

from nextrole import config, users
from nextrole.analysis import gap_with_coverage
from nextrole.integrations.github_issues import IssueContext, draft_issue
from nextrole.llm import get_llm
from nextrole.monitoring import UsageTracker, logger, with_step
from nextrole.prompts import CAREER_COACH_SYSTEM, preferences_block
from nextrole.rag.query_translation import QueryPlan, multi_query_search
from nextrole.resilience import call_tool, call_with_fallback, start_report
from nextrole.runtime import current_model, current_user_id
from nextrole.tools.cv_skills import extract_skills as _extract_skills
from nextrole.tools.esco_mapping import map_to_esco as _map_to_esco
from nextrole.tools.job_ad import compare_with_job_ad as _compare_with_job_ad
from nextrole.tools.job_search import search_job_postings as _search_job_postings
from nextrole.tools.job_search import source_fields
from nextrole.tools.occupation import (
    get_occupation_requirements as _get_occupation_requirements,
)

# Target role and current learning plan for propose_github_issue; set per turn by run_chat / run_chat_stream.
# A context variable reaches the tool threads, st.session_state does not.
_issue_context: ContextVar[IssueContext | None] = ContextVar("issue_context", default=None)


class KnowledgeHit(BaseModel):
    ad_id: int | None = None  # None for live ads
    esco_label: str
    score: float  # RRF score (bigger = better) with hybrid search, else Chroma distance (lower = better)
    content: str  # matching chunk of the job ad
    source: str = "JobSet"    # "JobSet" or "Arbeitnow"
    url: str | None = None    # live ads only
    title: str | None = None  # live ads only


class KnowledgeResult(BaseModel):
    """Structured result (Pydantic)."""

    plan: QueryPlan
    hits: list[KnowledgeHit]


def resilient(fn: Callable[..., dict]) -> Callable[..., dict]:
    """Tool body via resilience.call_tool: an exception or timeout becomes
    {"status": "error", "tool", "reason", "retryable"} for the LLM instead of crashing the turn."""
    @functools.wraps(fn)  # @tool reads the signature and docstring through __wrapped__
    def wrapper(*args, **kwargs) -> dict:
        return call_tool(fn.__name__, fn, *args, **kwargs)
    return wrapper


# --- Tools (docstrings are the tool descriptions the LLM sees) ---

@tool
@resilient
def extract_skills(cv_text: str) -> dict:
    """Extract the skills that are explicitly written in a CV.

    Args:
        cv_text: The full CV text.
    """
    return _extract_skills(cv_text).model_dump()


@tool
@resilient
def map_to_esco(skills: list[str]) -> dict:
    """Map free-text skills (e.g. from extract_skills) to ESCO skill names.

    Each match has esco_skill (use this name for compute_skill_gap), distance
    (cosine distance, smaller = more similar) and matched=false if no close ESCO skill was found.

    Args:
        skills: Skill names, e.g. ["Python", "SQL"].
    """
    return _map_to_esco(skills).model_dump()


@tool
@resilient
def get_occupation_requirements(role: str) -> dict:
    """Find the occupation that best matches a target role and its skills.

    Returns required skills (in many ads) and optional skills, plus match_score
    (0-1, share of search hits for this occupation; low means uncertain).

    Args:
        role: Target role in English, e.g. "Web developer".
    """
    return _get_occupation_requirements(role).model_dump()


@tool
@resilient
def compute_skill_gap(
    user_skills: list[str],
    required_skills: list[str],
    optional_skills: list[str] | None = None,
) -> dict:
    """Compare the user's skills with the required and optional skills of an occupation.

    Also counts skills as present that have an equal or similar name (see "matches") or that the
    user's skills clearly cover (e.g. "SQL" covers "use query languages", see "coverage").

    Args:
        user_skills: cv_skill AND esco_skill of every match from map_to_esco.
        required_skills: The "required" list from get_occupation_requirements.
        optional_skills: The "optional" list from get_occupation_requirements.
    """
    coverage, gap, matches = gap_with_coverage(user_skills, required_skills, optional_skills)
    return {
        **gap.model_dump(),
        "coverage": coverage.model_dump()["covered"],
        "matches": [m.model_dump() for m in matches],
    }


@tool
@resilient
def compare_with_job_ad(ad_text: str, user_skills: list[str | None]) -> dict:
    """Compare the user's skills with ONE specific job ad from the user's message.

    Use this whenever the user's latest message contains a job ad (pasted posting text in any language,
    or the text after a line "Job ad (from <file name>):"), INSTEAD of get_occupation_requirements
    and compute_skill_gap: the gap comes from the ad, not from the target role.
    Extracts the ad's required and nice-to-have skills, maps them to ESCO and computes the gap.
    Returns title (job title, may be null), have, missing_required, missing_nice_to_have, coverage
    and matches (which user skill matched which ad skill).

    Args:
        ad_text: The job ad text from the user's message, as written (without the CV and target role).
        user_skills: cv_skill AND esco_skill of EVERY match from map_to_esco, never None.
    """
    return _compare_with_job_ad(ad_text, user_skills).model_dump()


@tool
@resilient
def search_job_postings(role: str, esco_label: str | None = None, k: int = 5, include_live: bool = False) -> dict:
    """Search job ads for a role, as evidence for the answer. Cite JobSet hits by ad_id.

    Args:
        role: Role or skills to search for, in English.
        esco_label: Optional occupation filter (the "occupation" from get_occupation_requirements).
        k: Number of results.
        include_live: Also search current real job ads from Arbeitnow (source "Arbeitnow", mostly
            Germany/EU, often in German). Use it when the user asks for current or real job openings.
            The top k live hits come after the JobSet hits (own ranking: scores are not comparable).
            Live hits have no ad_id; cite them with a link to their url.
    """
    return _search_job_postings(role, esco_label, k, include_live).model_dump()


@tool
@resilient
def search_knowledge(question: str, include_live: bool = False) -> dict:
    """Search the job ad knowledge base for a general question in any language.

    Use this for questions about IT jobs and skills that need no CV.

    Args:
        question: The user's question.
        include_live: Also search current real job ads from Arbeitnow (source "Arbeitnow").
            Use it when the user asks about current or real job openings.
            The top live hits come after the JobSet hits (own ranking: scores are not comparable).
            Live hits have no ad_id; cite them with a link to their url.
    """
    collections = [config.COLLECTION_JOBS_AGENT] + ([config.COLLECTION_LIVE] if include_live else [])
    plan, results = multi_query_search(collections, question, hybrid=config.USE_HYBRID_FOR_KNOWLEDGE)
    hits = [
        KnowledgeHit(
            esco_label=doc.metadata["esco_label"],
            score=float(score),
            content=doc.page_content,
            **source_fields(doc.metadata),
        )
        for doc, score in results
    ]
    return KnowledgeResult(plan=plan, hits=hits).model_dump()


@tool
@resilient
def remember_preference(key: str, value: str) -> dict:
    """Save a preference for the logged-in user. Use ONLY when the user explicitly asks you to remember something.

    Args:
        key: One of "language" (e.g. "Deutsch" or "de"), "answer_length" ("short" or "detailed"),
            "target_role" (e.g. "Data engineer") or "note" (a short fact the user wants you to remember).
        value: The value to remember.
    """
    user_id = current_user_id()
    if user_id is None:
        return {"saved": False, "error": "Not logged in: guests have no memory. Log in to save preferences."}
    try:
        memory = users.remember_preference(user_id, key, value, source="chat")
    except ValueError as e:
        return {"saved": False, "error": str(e)}
    return {"saved": True, "key": memory.key, "value": memory.value}


@tool
@resilient
def propose_github_issue(skill: str) -> dict:
    """Drafts a GitHub issue for a skill. Does not create it; the user must confirm in the UI.

    Args:
        skill: The skill to learn, ideally its ESCO name (e.g. from compute_skill_gap or the learning plan).
    """
    return draft_issue(skill, _issue_context.get() or IssueContext(target_role="")).model_dump()


# No tool creates issues: only the user's confirm in the UI does (github_issues.create_issue)
TOOLS = [
    extract_skills,
    map_to_esco,
    get_occupation_requirements,
    compute_skill_gap,
    compare_with_job_ad,
    search_job_postings,
    search_knowledge,
    remember_preference,
    propose_github_issue,
]
# Turn with a job ad in the user's message: only these tools, so the agent cannot fall back to the
# target-role flow (get_occupation_requirements, compute_skill_gap, search_job_postings)
JOB_AD_TOOLS = [extract_skills, map_to_esco, compare_with_job_ad]


def tools_for_turn(job_ad: bool) -> list:
    return JOB_AD_TOOLS if job_ad else TOOLS


def build_system_prompt(language: str, preferences: dict[str, str] | None = None) -> str:
    return CAREER_COACH_SYSTEM.format(language=language) + preferences_block(preferences)


@wrap_model_call
def retry_and_fallback(request: ModelRequest, handler: Callable[[ModelRequest], ModelResponse]) -> ModelResponse:
    """Each agent LLM call: one retry, then the fallback model (tools stay bound)."""
    primary = current_model()
    return call_with_fallback(
        lambda model: handler(request if model == primary else request.override(model=get_llm(model))),
        step="chat",
        model=primary,
    )


def build_agent(language: str, preferences: dict[str, str] | None = None, job_ad: bool = False):
    return create_agent(
        model=get_llm(),
        tools=tools_for_turn(job_ad),
        system_prompt=build_system_prompt(language, preferences),
        middleware=[retry_and_fallback],
    )


def _parse(content):
    # Tool results arrive as JSON strings; keep raw text if not JSON
    try:
        return json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return content


def run_chat(
    messages: list[dict],
    language: str,
    run_config: RunnableConfig | None = None,
    preferences: dict[str, str] | None = None,
    issue_context: IssueContext | None = None,
    job_ad: bool = False,
) -> dict:
    """Run one agent turn. messages: [{"role": "user"|"assistant", "content": str}, ...].

    job_ad: the latest user message contains a job ad (tools.job_ad.is_job_ad_message) -> job-ad tools only.
    """
    _issue_context.set(issue_context)
    agent = build_agent(language, preferences, job_ad)
    report = start_report()
    logger.info("turn: messages=%d language=%s job_ad=%s", len(messages), language, job_ad, extra={"step": "chat"})
    try:
        # Callbacks in run_config also reach the LLM calls inside the tools
        state = agent.invoke({"messages": messages}, config=with_step(run_config, "chat"))
    except openai.APIError as e:
        raise RuntimeError(f"LLM call for the career coach failed ({type(e).__name__}): {e}") from e

    # Only look at messages created in this turn
    new_messages = state["messages"][len(messages):]
    results = {m.tool_call_id: m.content for m in new_messages if isinstance(m, ToolMessage)}

    tool_calls = []
    for m in new_messages:
        if isinstance(m, AIMessage):
            for call in m.tool_calls:
                tool_calls.append({
                    "name": call["name"],
                    "args": call["args"],
                    "result": _parse(results.get(call["id"])),
                })

    return {"answer": state["messages"][-1].text, "tool_calls": tool_calls, "fallback_models": report.fallback_models}


def run_chat_stream(
    messages: list[dict],
    language: str,
    run_config: RunnableConfig | None = None,
    preferences: dict[str, str] | None = None,
    issue_context: IssueContext | None = None,
    job_ad: bool = False,
) -> Iterator[dict]:
    """Run one agent turn and yield events while it runs (for the UI).

    Events: {"type": "tool_start", "id", "name", "args"},
            {"type": "tool_result", "id", "name", "result"},
            {"type": "answer", "text"},
            {"type": "fallback", "models"} at the end if the fallback model answered (part of) the turn.
    A failed tool has a result {"status": "error", "tool", "reason", "retryable"}.
    preferences: saved preferences of the logged-in user (None for guests).
    issue_context: target role and current learning plan for propose_github_issue drafts.
    job_ad: the latest user message contains a job ad (tools.job_ad.is_job_ad_message) -> job-ad tools only.
    """
    _issue_context.set(issue_context)
    agent = build_agent(language, preferences, job_ad)
    report = start_report()  # filled by the model calls of this turn, also in tool threads
    logger.info("turn: messages=%d language=%s job_ad=%s", len(messages), language, job_ad, extra={"step": "chat"})
    try:
        # "updates" yields {node_name: state_update} after each step
        stream = agent.stream(
            {"messages": messages}, config=with_step(run_config, "chat"), stream_mode="updates"
        )
        for chunk in stream:
            for update in chunk.values():
                if not isinstance(update, dict):
                    continue
                for m in update.get("messages", []):
                    if isinstance(m, AIMessage) and m.tool_calls:
                        for call in m.tool_calls:
                            yield {
                                "type": "tool_start",
                                "id": call["id"],
                                "name": call["name"],
                                "args": call["args"],
                            }
                    elif isinstance(m, AIMessage):
                        yield {"type": "answer", "text": m.text}
                    elif isinstance(m, ToolMessage):
                        yield {
                            "type": "tool_result",
                            "id": m.tool_call_id,
                            "name": m.name,
                            "result": _parse(m.content),
                        }
    except openai.APIError as e:
        raise RuntimeError(f"LLM call for the career coach failed ({type(e).__name__}): {e}") from e
    if report.fallback_models:
        yield {"type": "fallback", "models": sorted(set(report.fallback_models))}


if __name__ == "__main__":
    sample_cv = """Max Mustermann - Logistics coordinator
Hobby projects: data analysis with Python and SQL.
Built a small website with React. Version control with Git."""
    question = "I want to become a web developer. What am I missing?"

    tracker = UsageTracker()
    result = run_chat(
        [{"role": "user", "content": f"My CV:\n{sample_cv}\n\n{question}"}],
        language="Deutsch",
        run_config={"callbacks": [tracker]},
    )
    print("Tool calls:")
    for i, call in enumerate(result["tool_calls"], 1):
        print(f"  {i}. {call['name']}")
    print("\nAnswer:")
    print(result["answer"])
    print(f"\nUsage: {tracker.totals()}")
