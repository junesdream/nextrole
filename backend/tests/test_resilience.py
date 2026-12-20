"""Tests for resilience.py: tool wrapper, LLM retry + fallback, failure simulator, partial analysis (no API calls)."""
import json
import time

import httpx
import openai
import pytest
from langchain_core.messages import AIMessage

from nextrole import agent, analysis, config, resilience
from nextrole.evaluation.failure_check import (
    QUESTION,
    MockedSteps,
    fake_llms,
    tool_call_then_answer,
)
from nextrole.resilience import (
    call_tool,
    call_with_fallback,
    is_tool_error,
    rate_limit_error,
    set_simulation,
)

PRIMARY = config.LLM_MODEL
FALLBACK = config.FALLBACK_MODEL


@pytest.fixture(autouse=True)
def dev_mode(monkeypatch):
    monkeypatch.setattr(config, "DEV_MODE", True)
    monkeypatch.setattr(config, "LLM_RETRY_BACKOFF_S", 0)
    set_simulation()
    yield
    set_simulation()


def events(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def types(path) -> list[str]:
    return [e["type"] for e in events(path)]


def bad_request() -> openai.BadRequestError:
    request = httpx.Request("POST", "https://example.com")
    return openai.BadRequestError("model not found", response=httpx.Response(400, request=request), body=None)


# --- call_tool ---

def test_call_tool_returns_the_result():
    assert call_tool("map_to_esco", lambda x: x * 2, 21) == 42


def test_exception_becomes_structured_error(events_file):
    def broken():
        raise RuntimeError("vector DB down: secret CV text")

    result = call_tool("search_job_postings", broken)
    assert result == {
        "status": "error", "tool": "search_job_postings",
        "reason": "RuntimeError: vector DB down: secret CV text", "retryable": True,
    }
    [event] = events(events_file)
    assert (event["type"], event["tool"], event["error"]) == ("error", "search_job_postings", "RuntimeError")
    assert "secret" not in events_file.read_text(encoding="utf-8")  # only the error type is logged


def test_input_errors_are_not_retryable():
    def bad_input():
        raise ValueError("Role must not be empty.")

    assert call_tool("get_occupation_requirements", bad_input)["retryable"] is False


def test_timeout_returns_error_without_waiting_for_the_tool():
    start = time.perf_counter()
    result = call_tool("map_to_esco", time.sleep, 5, timeout_s=0.2)
    assert time.perf_counter() - start < 1.5
    assert is_tool_error(result) and "timeout" in result["reason"] and result["retryable"] is True


def test_tool_thread_sees_the_session_context():
    # Model, API key, user and simulation are context variables: they must reach the tool thread
    from nextrole.runtime import current_model, use_session
    use_session("google/gemini-3.8-flash", None)
    try:
        assert call_tool("extract_skills", current_model) == "google/gemini-3.8-flash"
    finally:
        use_session(None, None)


# --- Simulator ---

def test_simulated_unavailable_tool_never_runs():
    ran = []
    set_simulation("tool_unavailable", "map_to_esco")
    result = call_tool("map_to_esco", lambda: ran.append(1))
    assert is_tool_error(result) and "simulated" in result["reason"] and ran == []
    assert call_tool("search_job_postings", lambda: "other tools work") == "other tools work"


def test_simulated_timeout(monkeypatch):
    set_simulation("timeout", "search_knowledge")
    result = call_tool("search_knowledge", lambda: "never", timeout_s=0.2)
    assert is_tool_error(result) and "timeout" in result["reason"]


def test_simulator_is_off_without_dev_mode(monkeypatch):
    monkeypatch.setattr(config, "DEV_MODE", False)
    set_simulation("tool_unavailable", "map_to_esco")
    assert call_tool("map_to_esco", lambda: "ok") == "ok"
    set_simulation("llm_rate_limit")
    assert call_with_fallback(lambda model: model, step="test") == PRIMARY


# --- Agent tools ---

def test_agent_tool_returns_error_result_instead_of_raising():
    set_simulation("tool_unavailable", "map_to_esco")
    result = agent.map_to_esco.invoke({"skills": ["Python"]})
    assert result["status"] == "error" and result["tool"] == "map_to_esco"


def test_wrapper_keeps_tool_schema_and_descriptions():
    schema = agent.search_job_postings.args
    assert list(schema) == ["role", "esco_label", "k", "include_live"]
    assert schema["include_live"]["type"] == "boolean"
    # The whole docstring (incl. Args) is the description the LLM sees
    description = agent.search_job_postings.description
    assert description.startswith("Search job ads") and "include_live: Also search current real job ads" in description


def test_agent_turn_finishes_when_a_tool_fails(monkeypatch):
    set_simulation("tool_unavailable", "get_occupation_requirements")
    llm = fake_llms({PRIMARY: tool_call_then_answer("get_occupation_requirements", {"role": "Web dev"}, "Partial.")})
    monkeypatch.setattr(agent, "get_llm", llm)
    result = agent.run_chat(QUESTION, "English")
    assert result["answer"] == "Partial."
    assert result["tool_calls"][0]["result"]["status"] == "error"


def test_failed_tool_rule_is_in_the_system_prompt():
    prompt = agent.build_system_prompt("English")
    assert '"status": "error"' in prompt and "Never present partial" in prompt


# --- LLM retry + fallback ---

def flaky(errors: dict[str, list[Exception]]):
    """call(model): raises the next listed error of that model, else answers with the model name."""
    calls = []

    def call(model: str) -> str:
        calls.append(model)
        if errors.get(model):
            raise errors[model].pop(0)
        return f"answer from {model}"
    return call, calls


def test_success_needs_no_retry(events_file):
    call, calls = flaky({})
    assert call_with_fallback(call, "test") == f"answer from {PRIMARY}"
    assert calls == [PRIMARY] and types(events_file) == []


def test_rate_limit_is_retried_once_after_backoff(events_file, monkeypatch):
    sleeps = []
    monkeypatch.setattr(config, "LLM_RETRY_BACKOFF_S", 2.0)
    monkeypatch.setattr(resilience.time, "sleep", sleeps.append)
    call, calls = flaky({PRIMARY: [rate_limit_error()]})
    assert call_with_fallback(call, "test") == f"answer from {PRIMARY}"
    assert calls == [PRIMARY, PRIMARY] and sleeps == [2.0]
    assert types(events_file) == ["retry"]


def test_second_failure_falls_back(events_file):
    report = resilience.start_report()
    call, calls = flaky({PRIMARY: [rate_limit_error(), rate_limit_error()]})
    assert call_with_fallback(call, "chat") == f"answer from {FALLBACK}"
    assert calls == [PRIMARY, PRIMARY, FALLBACK]
    assert types(events_file) == ["retry", "fallback"]
    fallback = events(events_file)[1]
    assert (fallback["model"], fallback["from_model"], fallback["error"]) == (FALLBACK, PRIMARY, "RateLimitError")
    assert report.fallback_models == [FALLBACK] and report.retries == 1


def test_non_retryable_api_error_goes_straight_to_fallback(events_file):
    call, calls = flaky({PRIMARY: [bad_request()]})
    assert call_with_fallback(call, "test") == f"answer from {FALLBACK}"
    assert calls == [PRIMARY, FALLBACK] and types(events_file) == ["fallback"]


def test_error_when_fallback_fails_too():
    call, calls = flaky({PRIMARY: [rate_limit_error(), rate_limit_error()], FALLBACK: [rate_limit_error()]})
    with pytest.raises(openai.RateLimitError):
        call_with_fallback(call, "test")
    assert calls == [PRIMARY, PRIMARY, FALLBACK]


def test_no_fallback_when_the_fallback_model_is_chosen():
    call, calls = flaky({FALLBACK: [rate_limit_error(), rate_limit_error()]})
    with pytest.raises(openai.RateLimitError):
        call_with_fallback(call, "test", model=FALLBACK)
    assert calls == [FALLBACK, FALLBACK]


def test_other_errors_are_not_caught():
    def call(model):
        raise KeyError("bug")

    with pytest.raises(KeyError):
        call_with_fallback(call, "test")


def test_simulated_rate_limit_uses_fallback(events_file):
    set_simulation("llm_rate_limit")
    call, calls = flaky({})
    assert call_with_fallback(call, "test") == f"answer from {FALLBACK}"
    assert calls == [FALLBACK]  # the simulator rejects the chosen model before the call
    assert types(events_file) == ["error", "retry", "error", "fallback"]


def test_agent_answers_with_fallback_model(monkeypatch):
    set_simulation("llm_rate_limit")
    llm = fake_llms({PRIMARY: iter([]), FALLBACK: iter([AIMessage(content="from fallback")])})
    monkeypatch.setattr(agent, "get_llm", llm)
    stream = list(agent.run_chat_stream(QUESTION, "English"))
    assert {"type": "answer", "text": "from fallback"} in stream
    assert stream[-1] == {"type": "fallback", "models": [FALLBACK]}


# --- Partial analysis ---

def test_failed_step_keeps_finished_steps():
    with MockedSteps().active():
        set_simulation("tool_unavailable", "check_skill_coverage")
        progress = analysis.run_analysis_steps("CV", "Web developer")

    assert progress.error.step == "check_skill_coverage" and progress.error.retryable
    assert progress.statuses() == [
        ("extract_skills", "done"), ("map_to_esco", "done"), ("get_occupation_requirements", "done"),
        ("check_skill_coverage", "failed"), ("compute_skill_gap", "not run"), ("search_job_postings", "not run"),
    ]
    assert progress.gap is None and not progress.complete
    with pytest.raises(ValueError):
        progress.result()  # never a partial result as complete


def test_retry_runs_only_from_the_failed_step(monkeypatch):
    monkeypatch.setattr(config, "TOOL_TIMEOUT_S", 0.2)
    with MockedSteps().active() as steps:
        set_simulation("timeout", "search_job_postings")
        failed = analysis.run_analysis_steps("CV", "Web developer")
        set_simulation()
        done = analysis.run_analysis_steps("CV", "Web developer", failed)

    assert failed.error.step == "search_job_postings"
    assert done.complete and done.error is None
    assert steps.calls == {
        "extract_skills": 1, "map_to_esco": 1, "get_occupation_requirements": 1,
        "check_skill_coverage": 1, "search_job_postings": 1,  # the hanging call never reached the tool
    }
    assert done.result().occupation.occupation == "Web and multimedia developers"
    assert failed.jobs is None  # the retry works on a copy


def test_run_analysis_raises_on_a_failed_step():
    with MockedSteps().active():
        set_simulation("tool_unavailable", "map_to_esco")
        with pytest.raises(RuntimeError, match="map_to_esco"):
            analysis.run_analysis("CV", "Web developer")
