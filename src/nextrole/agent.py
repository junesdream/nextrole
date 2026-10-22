"""Career coach agent: wraps the NextRole tools for a LangChain v1 agent."""
import json
from collections.abc import Iterator

import openai
from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from nextrole import config
from nextrole.prompts import CAREER_COACH_SYSTEM
from nextrole.rag.query_translation import QueryPlan, multi_query_search
from nextrole.tools.cv_skills import extract_skills as _extract_skills
from nextrole.tools.cv_skills import get_llm
from nextrole.tools.esco_mapping import map_to_esco as _map_to_esco
from nextrole.tools.job_search import search_job_postings as _search_job_postings
from nextrole.tools.occupation import (
    get_occupation_requirements as _get_occupation_requirements,
)
from nextrole.tools.skill_coverage import check_skill_coverage
from nextrole.tools.skill_gap import compute_skill_gap as _compute_skill_gap


class KnowledgeHit(BaseModel):
    ad_id: int
    esco_label: str
    score: float  # Chroma distance (lower = more similar)
    content: str  # matching chunk of the job ad


class KnowledgeResult(BaseModel):
    """Structured result (Pydantic)."""

    plan: QueryPlan
    hits: list[KnowledgeHit]


# --- Tools (docstrings are the tool descriptions the LLM sees) ---

@tool
def extract_skills(cv_text: str) -> dict:
    """Extract the skills that are explicitly written in a CV.

    Args:
        cv_text: The full CV text.
    """
    return _extract_skills(cv_text).model_dump()


@tool
def map_to_esco(skills: list[str]) -> dict:
    """Map free-text skills (e.g. from extract_skills) to ESCO skill names.

    Each match has esco_skill (use this name for compute_skill_gap), a distance
    score and matched=false if no close ESCO skill was found.

    Args:
        skills: Skill names, e.g. ["Python", "SQL"].
    """
    return _map_to_esco(skills).model_dump()


@tool
def get_occupation_requirements(role: str) -> dict:
    """Find the occupation that best matches a target role and its skills.

    Returns required skills (in many ads) and optional skills, plus match_score
    (0-1, share of search hits for this occupation; low means uncertain).

    Args:
        role: Target role in English, e.g. "Web developer".
    """
    return _get_occupation_requirements(role).model_dump()


@tool
def compute_skill_gap(
    user_skills: list[str],
    required_skills: list[str],
    optional_skills: list[str] | None = None,
) -> dict:
    """Compare the user's skills with the required and optional skills of an occupation.

    Also counts skills as present that the user's skills clearly cover
    (e.g. "SQL" covers "use query languages"); see "coverage" for the reasons.

    Args:
        user_skills: ESCO skill names of the user (esco_skill from map_to_esco).
        required_skills: The "required" list from get_occupation_requirements.
        optional_skills: The "optional" list from get_occupation_requirements.
    """
    coverage = check_skill_coverage(user_skills, required_skills + (optional_skills or []))
    # Covered skills count as skills the user has
    extended = user_skills + [c.required_skill for c in coverage.covered]
    gap = _compute_skill_gap(extended, required_skills, optional_skills)
    return {**gap.model_dump(), "coverage": coverage.model_dump()["covered"]}


@tool
def search_job_postings(role: str, esco_label: str | None = None, k: int = 5) -> dict:
    """Search job ads for a role, as evidence for the answer. Cite hits by ad_id.

    Args:
        role: Role or skills to search for, in English.
        esco_label: Optional occupation filter (the "occupation" from get_occupation_requirements).
        k: Number of results.
    """
    return _search_job_postings(role, esco_label, k).model_dump()


@tool
def search_knowledge(question: str) -> dict:
    """Search the job ad knowledge base for a general question in any language.

    Use this for questions about IT jobs and skills that need no CV.

    Args:
        question: The user's question.
    """
    plan, results = multi_query_search(config.COLLECTION_JOBS, question)
    hits = [
        KnowledgeHit(
            ad_id=int(doc.metadata["ad_id"]),
            esco_label=doc.metadata["esco_label"],
            score=float(score),
            content=doc.page_content,
        )
        for doc, score in results
    ]
    return KnowledgeResult(plan=plan, hits=hits).model_dump()


TOOLS = [
    extract_skills,
    map_to_esco,
    get_occupation_requirements,
    compute_skill_gap,
    search_job_postings,
    search_knowledge,
]


def build_agent(language: str):
    return create_agent(
        model=get_llm(),
        tools=TOOLS,
        system_prompt=CAREER_COACH_SYSTEM.format(language=language),
    )


def _parse(content):
    # Tool results arrive as JSON strings; keep raw text if not JSON
    try:
        return json.loads(content)
    except (TypeError, json.JSONDecodeError):
        return content


def run_chat(messages: list[dict], language: str) -> dict:
    """Run one agent turn. messages: [{"role": "user"|"assistant", "content": str}, ...]."""
    agent = build_agent(language)
    try:
        state = agent.invoke({"messages": messages})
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

    return {"answer": state["messages"][-1].text, "tool_calls": tool_calls}


def run_chat_stream(messages: list[dict], language: str) -> Iterator[dict]:
    """Run one agent turn and yield events while it runs (for the UI).

    Events: {"type": "tool_start", "id", "name", "args"},
            {"type": "tool_result", "id", "name", "result"},
            {"type": "answer", "text"}.
    """
    agent = build_agent(language)
    try:
        # "updates" yields {node_name: state_update} after each step
        for chunk in agent.stream({"messages": messages}, stream_mode="updates"):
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


if __name__ == "__main__":
    sample_cv = """Max Mustermann - Logistics coordinator
Hobby projects: data analysis with Python and SQL.
Built a small website with React. Version control with Git."""
    question = "I want to become a web developer. What am I missing?"

    result = run_chat(
        [{"role": "user", "content": f"My CV:\n{sample_cv}\n\n{question}"}],
        language="Deutsch",
    )
    print("Tool calls:")
    for i, call in enumerate(result["tool_calls"], 1):
        print(f"  {i}. {call['name']}")
    print("\nAnswer:")
    print(result["answer"])
