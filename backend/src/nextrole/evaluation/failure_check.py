"""Check that NextRole recovers from failures, with the failure simulator (resilience.py).

Run: uv run python -m nextrole.evaluation.failure_check

No API calls: the LLM is a scripted fake model and the analysis steps are mocked, so only the
recovery logic is tested (tool wrapper, timeout, retry, fallback model, partial analysis + retry).
Events go to a temp file, not into logs/events.jsonl.
"""
import json
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from time import perf_counter
from typing import ClassVar
from unittest.mock import patch

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from pydantic import BaseModel

from nextrole import agent, analysis, config
from nextrole import llm as llm_module
from nextrole.resilience import rate_limit_error, set_simulation
from nextrole.tools import cv_skills
from nextrole.tools.cv_skills import ExtractedSkills
from nextrole.tools.esco_mapping import EscoMapping, SkillMatch
from nextrole.tools.job_search import JobSearchResult
from nextrole.tools.occupation import OccupationRequirements
from nextrole.tools.skill_coverage import SkillCoverage

OUT_FILE = config.DOCS_DIR / "failure-tests.md"
TIMEOUT_S = 1  # config.TOOL_TIMEOUT_S during the timeout scenarios (30 s in the app)
CV = "Data analysis with Python and SQL."
QUESTION = [{"role": "user", "content": f"Target role: Web developer\n\nMy CV:\n{CV}\n\nQuestion: What am I missing?"}]


# --- Fakes ---

class FakeChatModel(GenericFakeChatModel):
    """Scripted chat model that accepts tools (create_agent binds them)."""

    model_name: str = "fake"

    def bind_tools(self, tools, **kwargs):
        return self


def tool_call_then_answer(tool: str, args: dict, answer: str) -> Iterator[AIMessage]:
    return iter([
        AIMessage(content="", tool_calls=[{"name": tool, "args": args, "id": "call_1"}]),
        AIMessage(content=answer),
    ])


def fake_llms(scripts: dict[str, Iterator[AIMessage]]) -> Callable[..., FakeChatModel]:
    """get_llm replacement: one scripted model per model name."""
    models = {name: FakeChatModel(messages=messages, model_name=name) for name, messages in scripts.items()}
    return lambda model=None: models[model or config.LLM_MODEL]


class FakeStructuredLLM:
    """get_llm(model).with_structured_output(schema).invoke(...) -> fixed answer; records the model."""

    used: ClassVar[list[str]] = []

    def __init__(self, model: str | None = None) -> None:
        self.model = model or config.LLM_MODEL

    def with_structured_output(self, schema: type[BaseModel]):
        self.schema = schema
        return self

    def invoke(self, messages, config=None):
        FakeStructuredLLM.used.append(self.model)
        return self.schema(skills=["Python", "SQL"])


class MockedSteps:
    """Analysis step functions without LLM / vector DB; counts the calls per step."""

    def __init__(self) -> None:
        self.calls: dict[str, int] = {}

    def _count(self, name: str) -> None:
        self.calls[name] = self.calls.get(name, 0) + 1

    @contextmanager
    def active(self):
        occupation = OccupationRequirements(
            query="Web developer", occupation="Web and multimedia developers", esco_id=1, match_score=0.8,
            ad_count=85, required=["Python", "JavaScript"], optional=[], votes={"Web and multimedia developers": 4},
        )
        fakes = {
            "extract_skills": lambda cv, run_config=None: ExtractedSkills(skills=["Python", "SQL"]),
            "map_to_esco": lambda skills: EscoMapping(matches=[
                SkillMatch(cv_skill=s, esco_skill=s, distance=0.1, matched=True) for s in skills]),
            "get_occupation_requirements": lambda role: occupation,
            "check_skill_coverage": lambda *args: SkillCoverage(covered=[]),
            "search_evidence": lambda *args: ([], JobSearchResult(query="Web developer", hits=[])),
        }
        step_names = {"search_evidence": "search_job_postings"}  # calls are counted per step

        def counted(name, fn):
            def wrapper(*args, **kwargs):
                self._count(name)
                return fn(*args, **kwargs)
            return wrapper

        patches = [patch.object(analysis, name, counted(step_names.get(name, name), fn)) for name, fn in fakes.items()]
        patches.append(patch.object(analysis, "match_skills", lambda *args: []))  # no embedding calls, not a step
        for p in patches:
            p.start()
        try:
            yield self
        finally:
            for p in patches:
                p.stop()


# --- Helpers ---

class Events:
    """Events of one scenario (temp file)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def clear(self) -> None:
        self.path.write_text("", encoding="utf-8")

    def types(self) -> list[str]:
        return [json.loads(line)["type"] for line in self.path.read_text(encoding="utf-8").splitlines()]

    def summary(self) -> str:
        types = self.types()
        counts = {t: types.count(t) for t in ("error", "retry", "fallback") if t in types}
        return ", ".join(f"{n} {t}" for t, n in counts.items()) or "no events"


def run_turn(get_llm: Callable) -> tuple[str, list[dict], list[str]]:
    """One agent turn with the fake models: (answer, tool calls, fallback models)."""
    answer, calls, fallbacks = "", [], []
    with patch.object(agent, "get_llm", get_llm):
        for event in agent.run_chat_stream(QUESTION, "English"):
            if event["type"] == "tool_result":
                calls.append(event)
            elif event["type"] == "answer":
                answer = event["text"]
            elif event["type"] == "fallback":
                fallbacks = event["models"]
    return answer, calls, fallbacks


# --- Scenarios: (name, expected, run) with run() -> (result, passed) ---

def tool_unavailable_agent(events: Events) -> tuple[str, bool]:
    set_simulation("tool_unavailable", "map_to_esco")
    llm = fake_llms({config.LLM_MODEL: tool_call_then_answer(
        "map_to_esco", {"skills": ["Python"]}, "map_to_esco failed, so the skill gap is incomplete.")})
    answer, calls, _ = run_turn(llm)
    result = calls[0]["result"] if calls else {}
    passed = bool(answer) and result.get("status") == "error" and result.get("retryable") is True
    return (f"turn finished; tool result status={result.get('status')}, retryable={result.get('retryable')}; "
            f"{events.summary()}"), passed


def tool_unavailable_analysis(events: Events) -> tuple[str, bool]:
    with MockedSteps().active() as steps:
        set_simulation("tool_unavailable", "search_job_postings")
        first = analysis.run_analysis_steps(CV, "Web developer")
        done = [s for s, state in first.statuses() if state == "done"]
        set_simulation()  # the tool is back
        second = analysis.run_analysis_steps(CV, "Web developer", first)
    passed = (
        first.error is not None and first.error.step == "search_job_postings" and len(done) == 5
        and second.complete and steps.calls["extract_skills"] == 1 and steps.calls["search_job_postings"] == 1
    )
    return (f"1st run: {len(done)}/6 done, failed at {first.error.step if first.error else '-'}; "
            f"retry: complete={second.complete}, extract_skills ran {steps.calls['extract_skills']}x"), passed


def timeout_agent(events: Events) -> tuple[str, bool]:
    set_simulation("timeout", "get_occupation_requirements")
    llm = fake_llms({config.LLM_MODEL: tool_call_then_answer(
        "get_occupation_requirements", {"role": "Web developer"}, "The occupation lookup timed out.")})
    start = perf_counter()
    answer, calls, _ = run_turn(llm)
    seconds = perf_counter() - start
    result = calls[0]["result"] if calls else {}
    passed = bool(answer) and result.get("status") == "error" and "timeout" in result.get("reason", "") \
        and seconds < TIMEOUT_S + 3
    return f"error after {seconds:.1f} s: {result.get('reason')}; {events.summary()}", passed


def timeout_analysis(events: Events) -> tuple[str, bool]:
    with MockedSteps().active() as steps:
        set_simulation("timeout", "check_skill_coverage")
        first = analysis.run_analysis_steps(CV, "Web developer")
        set_simulation()
        second = analysis.run_analysis_steps(CV, "Web developer", first)
    passed = (
        first.error is not None and first.error.step == "check_skill_coverage" and first.gap is None
        and second.complete and steps.calls["extract_skills"] == 1 and steps.calls["get_occupation_requirements"] == 1
    )
    return (f"failed at {first.error.step if first.error else '-'} (no gap, no plan); "
            f"retry from there: complete={second.complete}"), passed


def rate_limit_agent(events: Events) -> tuple[str, bool]:
    set_simulation("llm_rate_limit")
    llm = fake_llms({
        config.LLM_MODEL: iter([]),  # never answers: the simulator rejects it first
        config.FALLBACK_MODEL: iter([AIMessage(content="Answer from the fallback model.")]),
    })
    answer, _, fallbacks = run_turn(llm)
    types = events.types()
    passed = answer == "Answer from the fallback model." and fallbacks == [config.FALLBACK_MODEL] \
        and types.count("retry") == 1 and types.count("fallback") == 1
    return f"answer by {', '.join(fallbacks) or '-'}; {events.summary()}", passed


def rate_limit_structured(events: Events) -> tuple[str, bool]:
    set_simulation("llm_rate_limit")
    FakeStructuredLLM.used = []
    with patch.object(llm_module, "get_llm", FakeStructuredLLM):
        skills = cv_skills.extract_skills(CV).skills
    passed = skills == ["Python", "SQL"] and FakeStructuredLLM.used == [config.FALLBACK_MODEL]
    return f"extract_skills answered by {', '.join(FakeStructuredLLM.used)}; {events.summary()}", passed


class AlwaysRateLimitedLLM(FakeStructuredLLM):
    """Every model answers 429 (a real rate limit, not the simulator)."""

    def invoke(self, messages, config=None):
        FakeStructuredLLM.used.append(self.model)
        raise rate_limit_error()


def rate_limit_everywhere(events: Events) -> tuple[str, bool]:
    FakeStructuredLLM.used = []
    with patch.object(llm_module, "get_llm", AlwaysRateLimitedLLM):
        try:
            cv_skills.extract_skills(CV)
        except RuntimeError as e:
            tried = " -> ".join(FakeStructuredLLM.used)
            expected_order = [config.LLM_MODEL, config.LLM_MODEL, config.FALLBACK_MODEL]
            return (f"RuntimeError ({type(e.__cause__).__name__}) after {tried}; {events.summary()}",
                    FakeStructuredLLM.used == expected_order)
    return "no error", False


SCENARIOS = [
    ("tool_unavailable: agent tool map_to_esco",
     "turn finishes; tool returns status=error, retryable=true; error event", tool_unavailable_agent),
    ("tool_unavailable: analysis step search_job_postings",
     "5/6 steps kept; retry runs only the failed step", tool_unavailable_analysis),
    (f"timeout: agent tool get_occupation_requirements ({TIMEOUT_S} s)",
     f"error result 'timeout' after ~{TIMEOUT_S} s; turn finishes", timeout_agent),
    ("timeout: analysis step check_skill_coverage",
     "no gap/plan from partial data; retry resumes at the failed step", timeout_analysis),
    ("llm_rate_limit: agent (chat)",
     f"1 retry, then fallback {config.FALLBACK_MODEL} answers; fallback shown", rate_limit_agent),
    ("llm_rate_limit: structured call (extract_skills)",
     "retry, then result from the fallback model", rate_limit_structured),
    ("llm_rate_limit: chosen and fallback model both rate limited (fake 429)",
     "retry, fallback, then a clear error instead of a crash", rate_limit_everywhere),
]


def main() -> None:
    rows = []
    with tempfile.TemporaryDirectory() as tmp, \
            patch.object(config, "EVENTS_FILE", Path(tmp) / "events.jsonl"), \
            patch.object(config, "DEV_MODE", True), \
            patch.object(config, "TOOL_TIMEOUT_S", TIMEOUT_S), \
            patch.object(config, "LLM_RETRY_BACKOFF_S", 0):
        events = Events(config.EVENTS_FILE)
        for name, expected, run in SCENARIOS:
            events.clear()
            try:
                result, passed = run(events)
            except Exception as e:  # noqa: BLE001 - a crash is exactly what must not happen
                result, passed = f"crash: {type(e).__name__}: {e}", False
            finally:
                set_simulation()
            rows.append({"scenario": name, "expected": expected, "result": result, "pass": passed})
            print(f"[{'PASS' if passed else 'FAIL'}] {name}: {result}")

    passed = sum(r["pass"] for r in rows)
    summary = f"{passed}/{len(rows)} passed"
    lines = [
        "# Failure tests",
        "",
        "Goal: NextRole recovers from failures instead of crashing, and never shows partial results as complete.",
        "",
        "Recovery in NextRole (`resilience.py`):",
        (f"1. **Tool wrapper** (`call_tool`): every agent tool and analysis step runs with a timeout "
         f"(`TOOL_TIMEOUT_S` = {config.TOOL_TIMEOUT_S} s). Exceptions and timeouts become "
         '`{"status": "error", "tool", "reason", "retryable"}`; the system prompt tells the coach to say what is missing.'),
        (f"2. **LLM retry + fallback** (`call_with_fallback`): a rate limit / API error is retried once after "
         f"{config.LLM_RETRY_BACKOFF_S:g} s, then the call goes to `{config.FALLBACK_MODEL}`. "
         "The chat shows \"Answered with fallback model …\"."),
        ("3. **Partial analysis**: finished steps are kept; the plan page shows ✅ / ⚠️ per step and "
         "\"Retry failed steps\" runs only from the failed step. No learning plan is built from a partial analysis."),
        "4. **Events**: every failure, retry and fallback is logged (types `error`, `retry`, `fallback`) for the Analytics page.",
        "",
        f"- Date: {date.today().isoformat()}",
        "- Failures come from the developer failure simulator (`NEXTROLE_DEV=1`).",
        (f"- No API calls: the LLM is a scripted fake model, analysis steps are mocked; "
         f"timeouts use {TIMEOUT_S} s instead of {config.TOOL_TIMEOUT_S} s."),
        "",
        "| scenario | expected | result | pass |",
        "|---|---|---|---|",
        *(
            f"| {r['scenario']} | {r['expected']} | {r['result'].replace('|', '/')} | {'✅' if r['pass'] else '❌'} |"
            for r in rows
        ),
        "",
        f"**Result: {summary}**",
        "",
    ]
    OUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n{summary}")
    print(f"Saved to {OUT_FILE}")


if __name__ == "__main__":
    main()
