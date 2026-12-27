"""Learning resources from the public Context7 MCP server (streamable HTTP).

Tools (from list_tools, see scripts/context7_list_tools.py):
- resolve-library-id(query, libraryName) -> text list of matching libraries
- query-docs(libraryId, query, language?) -> doc excerpts as text

Flow: skill -> library name (LLM, or "none") -> up to 3 candidates -> user picks one -> docs excerpt.
"""
import asyncio
import logging
import re
from collections import Counter
from collections.abc import Awaitable, Callable
from time import perf_counter
from typing import Literal

import httpx2
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client
from pydantic import BaseModel

from nextrole import config
from nextrole.llm import invoke_structured
from nextrole.prompts import SKILL_TO_LIBRARY_SYSTEM
from nextrole.runtime import redact

logger = logging.getLogger("nextrole")

RESOLVE_TOOL = "resolve-library-id"
DOCS_TOOL = "query-docs"

NOT_APPLICABLE_MESSAGE = "No library documentation for this skill (Context7 covers libraries and frameworks only)."
NOT_FOUND_TEXT = "No libraries found"  # resolve-library-id answers with a tool error then

_LIBRARY_ID = re.compile(r"Context7-compatible library ID:\s*(\S+)")
_TITLE = re.compile(r"Title:\s*(.+)")
_CODE_BLOCK = re.compile(r"```.*?(?:```|$)", re.DOTALL)  # also a block cut off at the end
_MD_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|>~])")  # "\." -> "."
_MD_BOLD = re.compile(r"\*{2,}")  # "**bold**" markers and stray "****"


class LibraryChoice(BaseModel):
    """Structured LLM output."""

    library: str  # official name, or "none"


class LibraryCandidate(BaseModel):
    title: str       # e.g. "TypeScript"
    library_id: str  # e.g. "/microsoft/typescript"
    url: str         # Context7 page of the library


class ResourceProposal(BaseModel):
    skill: str
    library_name: str | None = None  # LLM mapping of the skill, e.g. "HTML"
    candidates: list[LibraryCandidate] = []
    status: Literal["found", "not_found", "not_applicable", "error"]
    message: str | None = None  # for not_found / not_applicable
    error: str | None = None


class DocsSnippet(BaseModel):
    library_id: str
    snippet: str | None = None  # plain text, no code blocks
    error: str | None = None


class Context7Error(Exception):
    """Context7 answered with a tool error."""


def skill_to_library(skill: str, run_config: RunnableConfig | None = None) -> str | None:
    """Library / framework / language for a plan skill, or None if the skill has none."""
    messages = [SystemMessage(SKILL_TO_LIBRARY_SYSTEM), HumanMessage(skill)]
    choice = invoke_structured(LibraryChoice, messages, run_config, "skill_to_library")
    name = choice.library.strip().strip('"')
    return None if name.lower() in {"", "none"} else name


def _text(result) -> str:
    """Joined text content of a CallToolResult; tool errors raise Context7Error."""
    text = "\n".join(c.text for c in result.content if getattr(c, "type", None) == "text")
    if result.is_error and NOT_FOUND_TEXT not in text:
        raise Context7Error(text or "tool error")
    return text


def _root_cause(e: BaseException) -> BaseException:
    """The MCP client wraps errors in (nested) ExceptionGroups; return the first real one."""
    while isinstance(e, BaseExceptionGroup) and e.exceptions:
        e = e.exceptions[0]
    return e


def _error_message(e: BaseException, timeout_s: float) -> str:
    cause = _root_cause(e)
    if isinstance(cause, TimeoutError):
        return f"Context7 did not answer within {timeout_s:g} s."
    return f"Context7 request failed ({type(cause).__name__}): {cause}"


def parse_candidates(libraries: str, limit: int = config.CONTEXT7_MAX_CANDIDATES) -> list[LibraryCandidate]:
    """First `limit` libraries of a resolve-library-id answer (blocks separated by dashes)."""
    candidates = []
    for block in re.split(r"\n-{5,}\n", libraries):
        library_id = _LIBRARY_ID.search(block)
        if not library_id:
            continue
        title = _TITLE.search(block)
        candidates.append(LibraryCandidate(
            title=title.group(1).strip() if title else library_id.group(1),
            library_id=library_id.group(1),
            url=f"https://context7.com{library_id.group(1)}",
        ))
        if len(candidates) == limit:
            break
    return candidates


def plain_text(docs: str, limit: int = config.CONTEXT7_SNIPPET_CHARS) -> str:
    """First `limit` chars of the docs without code blocks, source lines, separators, '#', bold markers
    and markdown escapes."""
    lines = []
    for line in _CODE_BLOCK.sub("", docs).splitlines():
        line = _MD_BOLD.sub("", _MD_ESCAPE.sub(r"\1", line)).strip().lstrip("#").strip()
        if line and not line.startswith("Source:") and set(line) != {"-"}:
            lines.append(line)
    return "\n".join(lines)[:limit].strip()


async def _call(tool: str, arguments: dict, timeout_s: float) -> str:
    """One Context7 tool call in its own MCP session."""
    headers = {"CONTEXT7_API_KEY": config.CONTEXT7_API_KEY} if config.CONTEXT7_API_KEY else None
    http_client = create_mcp_http_client(headers=headers, timeout=httpx2.Timeout(timeout_s))
    async with http_client, Client(
        streamable_http_client(config.CONTEXT7_MCP_URL, http_client=http_client),
        read_timeout_seconds=timeout_s,
    ) as client:
        return _text(await client.call_tool(tool, arguments))


def _run[T](make: Callable[[], Awaitable[T]], timeout_s: float) -> T:
    return asyncio.run(asyncio.wait_for(make(), timeout_s))


def _log(skill: str, status: str, start: float, detail: str, error: str | None) -> None:
    logger.log(
        logging.WARNING if error else logging.INFO,
        "skill=%r status=%s %s duration=%.1fs%s",
        skill, status, detail, perf_counter() - start, f" error={error}" if error else "",
        extra={"step": "context7"},
    )


def library_labels(candidates: list[LibraryCandidate]) -> dict[str, str]:
    """Radio label per library id, in candidate order: the title, plus the id as inline code if another
    library has the same title. Streamlit stores a radio choice as its label, so two equal labels would
    always select the same library (and show its excerpt)."""
    titles = Counter(c.title for c in {c.library_id: c for c in candidates}.values())
    labels: dict[str, str] = {}
    for c in candidates:
        labels.setdefault(c.library_id, c.title if titles[c.title] == 1 else f"{c.title} · `{c.library_id}`")
    return labels


def find_resources(
    skill: str, timeout_s: float = 20, run_config: RunnableConfig | None = None
) -> ResourceProposal:
    """Map the skill to a library and resolve up to 3 Context7 candidates. Never raises."""
    start = perf_counter()
    library_name = None
    try:
        library_name = skill_to_library(skill, run_config)
    except Exception as e:  # noqa: BLE001 - LLM / API key errors: error status, never a crash
        proposal = ResourceProposal(
            skill=skill, status="error", error=redact(f"Could not map the skill to a library ({type(e).__name__}): {e}")
        )
    else:
        if library_name is None:
            proposal = ResourceProposal(skill=skill, status="not_applicable", message=NOT_APPLICABLE_MESSAGE)
        else:
            query = f"Getting started with {library_name}"
            try:
                libraries = _run(
                    lambda: _call(RESOLVE_TOOL, {"query": query, "libraryName": library_name}, timeout_s), timeout_s
                )
            except Exception as e:  # noqa: BLE001 - timeouts, connection/HTTP/tool errors: shown in the UI, plan unchanged
                proposal = ResourceProposal(
                    skill=skill, library_name=library_name, status="error", error=_error_message(e, timeout_s)
                )
            else:
                candidates = parse_candidates(libraries)
                proposal = ResourceProposal(
                    skill=skill,
                    library_name=library_name,
                    candidates=candidates,
                    status="found" if candidates else "not_found",
                    message=None if candidates else f"Context7 has no documentation for '{library_name}'.",
                )
    _log(
        skill, proposal.status, start,
        f"library={library_name} candidates={[c.library_id for c in proposal.candidates]}", proposal.error,
    )
    return proposal


def fetch_snippet(candidate: LibraryCandidate, skill: str, timeout_s: float = 20) -> DocsSnippet:
    """Plain-text docs excerpt of the chosen library. Never raises."""
    start = perf_counter()
    arguments = {"libraryId": candidate.library_id, "query": f"Getting started with {candidate.title}"}
    try:
        docs = _run(lambda: _call(DOCS_TOOL, arguments, timeout_s), timeout_s)
    except Exception as e:  # noqa: BLE001 - any Context7 failure is shown in the UI, never a crash
        result = DocsSnippet(library_id=candidate.library_id, error=_error_message(e, timeout_s))
    else:
        result = DocsSnippet(library_id=candidate.library_id, snippet=plain_text(docs) or None)
    _log(skill, "docs_error" if result.error else "docs", start, f"library_id={candidate.library_id}", result.error)
    return result
