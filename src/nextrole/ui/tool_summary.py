"""One plain-English line per agent tool call for the chat (pure functions, no Streamlit, so tests can import it)."""
from typing import Any

from nextrole.resilience import is_tool_error
from nextrole.text_utils import shorten_preview

ERROR_PREVIEW_CHARS = 300  # error text in the chat: start only, full text in an expander


def _count(n: int, word: str, plural: str | None = None) -> str:
    """"1 skill", "3 skills"."""
    return f"{n} {word if n == 1 else plural or word + 's'}"


def _ads(result: dict) -> str:
    hits = result.get("hits") or []
    live = sum(1 for h in hits if isinstance(h, dict) and h.get("source") == "Arbeitnow")
    return f"→ {_count(len(hits), 'job ad')} retrieved" + (f" ({live} live)" if live else "")


def is_error_text(result: Any) -> bool:
    """Plain error text instead of a JSON result, e.g. LangChain's "Error invoking tool ..." for invalid arguments."""
    return isinstance(result, str) and result.startswith("Error ")


def error_preview(text: str) -> tuple[str, bool]:
    """(start of the error text, shortened): the full text can repeat all tool arguments, e.g. the whole job ad."""
    return shorten_preview(text, ERROR_PREVIEW_CHARS)


def result_display(result: Any) -> str:
    """How the chat shows a tool result: "json" (dict, list or None), "error" (error text) or "text" (other text)."""
    if result is None or isinstance(result, (dict, list)):
        return "json"
    return "error" if is_error_text(result) else "text"


def summarize_tool_result(name: str, result: Any) -> str:
    """Short summary of a tool result, e.g. "→ 12 skills found". Unknown tools or shapes get a generic line."""
    if result is None:
        return "→ no result"
    if is_tool_error(result):
        return f"→ failed: {result.get('reason') or 'unknown error'}"
    if is_error_text(result):
        # The full text repeats all arguments (e.g. the whole job ad): shown under "Result"
        return "→ failed: the tool call was rejected (see Result)"
    if not isinstance(result, dict):
        return "→ result received"
    try:
        if name == "extract_skills":
            return f"→ {_count(len(result['skills']), 'skill')} found"
        if name == "map_to_esco":
            matches = result["matches"]
            matched = sum(1 for m in matches if m.get("matched"))
            return f"→ {matched} of {_count(len(matches), 'skill')} mapped to ESCO"
        if name == "get_occupation_requirements":
            return f"→ {result['occupation']} · {_count(len(result['required']), 'required skill')}"
        if name == "compute_skill_gap":
            return (f"→ {_count(len(result['missing']), 'missing skill')}, "
                    f"{_count(len(result['have']), 'skill')} you already have")
        if name == "compare_with_job_ad":
            missing = len(result["missing_required"]) + len(result["missing_nice_to_have"])
            have = len(result["have"])
            return f"→ ad needs {_count(missing + have, 'skill')}: {missing} missing, {have} you have"
        if name in ("search_job_postings", "search_knowledge"):
            return _ads(result)
        if name == "remember_preference":
            if result.get("saved"):
                return f"→ saved {result['key']}"
            return f"→ not saved: {result['error']}" if result.get("error") else "→ not saved"
        if name == "propose_github_issue":
            return f"→ issue drafted: {result['title']} (not created yet)"
    except (KeyError, TypeError):
        pass  # unexpected shape: generic line below
    return "→ result received"
