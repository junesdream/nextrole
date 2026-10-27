"""Tests for the Context7 integration (MCP calls mocked, no network)."""
import asyncio
import csv
import io
import json
from typing import Self

import pytest

from nextrole.integrations import context7
from nextrole.integrations.context7 import (
    DOCS_TOOL,
    RESOLVE_TOOL,
    LibraryCandidate,
    LibraryChoice,
    fetch_snippet,
    find_resources,
    plain_text,
    skill_to_library,
)
from nextrole.tools import cv_skills
from nextrole.tools.learning_plan import LearningPlan, PlanStep, add_resource

LIBRARIES = """Available Libraries:

- Title: HTML
- Context7-compatible library ID: /w3c/html
- Description: The HTML standard.
----------
- Title: HTML Reference
- Context7-compatible library ID: /websites/html-reference
- Description: HTML reference.
----------
- Title: Sanitize HTML
- Context7-compatible library ID: /apostrophecms/sanitize-html
----------
- Title: HTML Tidy
- Context7-compatible library ID: /htacg/tidy-html5
"""
DOCS = """### Basic HTML5 document

Source: https://github.com/w3c/html/blob/main/README.md

A minimal HTML5 page needs a doctype, html, head and body.

```html
<!DOCTYPE html>
<html><body>CODE_MARKER</body></html>
```

--------------------------------

### Lists

""" + "Lists group items. " * 50


class FakeContent:
    type = "text"

    def __init__(self, text: str) -> None:
        self.text = text


class FakeResult:
    def __init__(self, text: str, is_error: bool = False) -> None:
        self.content = [FakeContent(text)]
        self.is_error = is_error


class FakeClient:
    """Stands in for mcp.Client; answers each tool with a fixed result."""

    def __init__(self, answers: dict) -> None:
        self.answers = answers
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, *args, **kwargs) -> "FakeClient":
        return self

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc) -> None:
        return None

    async def call_tool(self, name: str, arguments: dict) -> FakeResult:
        self.calls.append((name, arguments))
        answer = self.answers[name]
        if isinstance(answer, BaseException):
            raise answer
        return answer


@pytest.fixture
def fake_client(monkeypatch):
    def install(answers: dict, library: str | None = "HTML") -> FakeClient:
        client = FakeClient(answers)
        monkeypatch.setattr(context7, "Client", client)
        monkeypatch.setattr(context7, "skill_to_library", lambda skill, run_config=None: library)
        return client
    return install


CANDIDATE = LibraryCandidate(title="HTML", library_id="/w3c/html", url="https://context7.com/w3c/html")


def test_found_returns_up_to_three_candidates(fake_client):
    client = fake_client({context7.RESOLVE_TOOL: FakeResult(LIBRARIES)})
    proposal = find_resources("use markup languages")
    assert proposal.status == "found"
    assert proposal.library_name == "HTML"
    assert [c.library_id for c in proposal.candidates] == [
        "/w3c/html", "/websites/html-reference", "/apostrophecms/sanitize-html",
    ]
    assert proposal.candidates[0] == CANDIDATE
    # Context7 is searched with the library name, not the ESCO skill text; no docs fetched yet
    assert client.calls == [(RESOLVE_TOOL, {"query": "Getting started with HTML", "libraryName": "HTML"})]


def test_skill_without_library_is_not_applicable(fake_client):
    client = fake_client({}, library=None)
    proposal = find_resources("analyse software specifications")
    assert proposal.status == "not_applicable"
    assert proposal.message == context7.NOT_APPLICABLE_MESSAGE
    assert proposal.candidates == []
    assert client.calls == []  # Context7 is not called


def test_skill_to_library_maps_none_to_none(monkeypatch):
    class FakeLLM:
        def __init__(self, answer: str) -> None:
            self.answer = answer

        def with_structured_output(self, schema):
            return self

        def invoke(self, messages, config=None):
            return LibraryChoice(library=self.answer)

    for answer, expected in [("HTML", "HTML"), ("none", None), (" None ", None), ('"Java"', "Java")]:
        # LLM calls go through cv_skills.invoke_structured -> get_llm(model)
        monkeypatch.setattr(cv_skills, "get_llm", lambda model=None, answer=answer: FakeLLM(answer))
        assert skill_to_library("some skill") == expected


def test_llm_error_becomes_error_status(monkeypatch):
    def failing(skill, run_config=None):
        raise RuntimeError("no API key")

    monkeypatch.setattr(context7, "skill_to_library", failing)
    proposal = find_resources("Java")
    assert proposal.status == "error"
    assert "no API key" in proposal.error


def test_no_library_is_not_found(fake_client):
    # Context7 answers "No libraries found" as a tool error
    fake_client({context7.RESOLVE_TOOL: FakeResult('No libraries found for "Xqz". Try a different term.', True)})
    proposal = find_resources("xqz")
    assert proposal.status == "not_found"
    assert proposal.candidates == []


def test_snippet_is_plain_text_without_code(fake_client):
    client = fake_client({context7.DOCS_TOOL: FakeResult(DOCS)})
    docs = fetch_snippet(CANDIDATE, "use markup languages")
    assert docs.error is None
    assert docs.snippet.startswith("Basic HTML5 document\nA minimal HTML5 page")
    assert len(docs.snippet) <= 400
    for noise in ("CODE_MARKER", "```", "Source:", "---", "#"):
        assert noise not in docs.snippet
    # Only the chosen library is fetched
    assert client.calls == [(DOCS_TOOL, {"libraryId": "/w3c/html", "query": "Getting started with HTML"})]


def test_snippet_has_no_markdown_escapes_or_bold_markers():
    docs = "**Install** the package\\. Run `npm i` \\(once\\)\\.\n****\nUse \\-\\-save\\!"
    assert plain_text(docs) == "Install the package. Run `npm i` (once).\nUse --save!"


def test_timeout_becomes_error_status(monkeypatch):
    monkeypatch.setattr(context7, "skill_to_library", lambda skill, run_config=None: "HTML")

    async def slow_call(tool: str, arguments: dict, timeout_s: float):
        await asyncio.sleep(5)

    monkeypatch.setattr(context7, "_call", slow_call)
    proposal = find_resources("HTML", timeout_s=0.05)
    assert proposal.status == "error"
    assert "did not answer within" in proposal.error
    assert "did not answer within" in fetch_snippet(CANDIDATE, "HTML", timeout_s=0.05).error


def test_connection_error_in_exception_group_becomes_error_status(fake_client):
    fake_client({context7.RESOLVE_TOOL: ExceptionGroup("task group", [ConnectionError("connection refused")])})
    proposal = find_resources("HTML")
    assert proposal.status == "error"
    assert "ConnectionError" in proposal.error and "connection refused" in proposal.error


def test_tool_error_becomes_error_status(fake_client):
    fake_client({context7.RESOLVE_TOOL: FakeResult("Rate limit exceeded", is_error=True)})
    proposal = find_resources("HTML")
    assert proposal.status == "error"
    assert "Rate limit exceeded" in proposal.error


def test_duplicate_resource_is_ignored():
    step = PlanStep(skill="use markup languages", why="ad 1", action="Learn", duration_weeks=2, evidence_ad_ids=[])
    resource = {"title": "HTML docs", "url": "https://context7.com/w3c/html", "library": "HTML"}
    assert add_resource(step, resource) is True
    # Same URL with another link text is the same resource
    assert add_resource(step, {**resource, "title": "Other text"}) is False
    assert step.resources == [resource]


def test_resources_are_not_in_llm_schema_but_in_dump():
    step = PlanStep(skill="CSS", why="", action="", duration_weeks=1, evidence_ad_ids=[])
    assert step.resources == []
    assert "resources" not in json.dumps(LearningPlan.model_json_schema())
    assert "resources" in step.model_dump()


def test_csv_export_contains_resources():
    from nextrole.export import plan_to_csv

    step = PlanStep(skill="CSS", why="", action="", duration_weeks=1, evidence_ad_ids=[])
    add_resource(step, {"title": "CSS Almanac", "url": "https://context7.com/websites/css", "library": "CSS"})
    rows = list(csv.DictReader(io.StringIO(plan_to_csv(LearningPlan(summary="", steps=[step]), "Web dev"))))
    assert rows[0]["resources"] == "CSS Almanac <https://context7.com/websites/css>"
