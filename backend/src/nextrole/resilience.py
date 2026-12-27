"""Recovering from failures: tool timeouts and errors, LLM retry + fallback model, failure simulator.

- call_tool(): runs a tool or analysis step with a timeout; errors become a structured result
  {"status": "error", "tool", "reason", "retryable"} instead of an exception.
- call_with_fallback(): one LLM call; a rate limit / API error is retried once after a backoff,
  then the call goes to config.FALLBACK_MODEL.
- Failure simulator (dev only, config.DEV_MODE): makes a tool unavailable or hang, or the chosen
  model answer with a rate limit. Set per UI run with set_simulation(); used only in this module.

Failures, retries and fallbacks are logged as events (types error, retry, fallback).
"""
import contextvars
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from time import perf_counter
from typing import Any, Literal

import httpx
import openai

from nextrole import config
from nextrole.monitoring import log_event, logger
from nextrole.runtime import current_model, redact

SimulationKind = Literal["none", "tool_unavailable", "timeout", "llm_rate_limit"]
SIMULATION_KINDS: tuple[SimulationKind, ...] = ("none", "tool_unavailable", "timeout", "llm_rate_limit")
# Agent tools and analysis / plan steps that can be made to fail
SIMULATABLE_TOOLS = [
    "extract_skills",
    "map_to_esco",
    "get_occupation_requirements",
    "check_skill_coverage",
    "compute_skill_gap",
    "search_job_postings",
    "search_knowledge",
    "remember_preference",
    "create_learning_plan",
    "create_github_issue",
]

# Errors worth a retry of the same model; other API errors go straight to the fallback model
RETRYABLE_LLM_ERRORS = (
    openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError, openai.InternalServerError,
)
# Tool errors caused by the input: running the tool again gives the same error
NOT_RETRYABLE_TOOL_ERRORS = (ValueError, TypeError, KeyError)
MAX_REASON_CHARS = 200


class ToolUnavailableError(RuntimeError):
    """A tool or its backend (vector DB, API) cannot be reached."""


# --- Failure simulator (dev only) ---

@dataclass(frozen=True)
class Simulation:
    kind: SimulationKind = "none"
    tool: str | None = None  # for tool_unavailable / timeout


# None = no simulation set in this context (same as Simulation())
_simulation: contextvars.ContextVar[Simulation | None] = contextvars.ContextVar("simulation", default=None)


def set_simulation(kind: SimulationKind = "none", tool: str | None = None) -> None:
    """Simulated failure for this run (also reaches tool threads). Ignored unless config.DEV_MODE."""
    _simulation.set(Simulation(kind, tool))


def active_simulation() -> Simulation:
    return (_simulation.get() or Simulation()) if config.DEV_MODE else Simulation()


def _simulate_tool(name: str) -> None:
    sim = active_simulation()
    if sim.tool != name:
        return
    if sim.kind == "tool_unavailable":
        raise ToolUnavailableError(f"{name} is unavailable (simulated)")
    if sim.kind == "timeout":
        # Hang longer than any timeout; the caller stops waiting, this daemon thread ends later
        time.sleep(config.TOOL_TIMEOUT_S + 5)


def rate_limit_error(message: str = "Rate limit exceeded") -> openai.RateLimitError:
    """An HTTP 429 error as the OpenAI client raises it (simulator and tests)."""
    request = httpx.Request("POST", f"{config.OPENROUTER_BASE_URL}/chat/completions")
    return openai.RateLimitError(message, response=httpx.Response(429, request=request), body=None)


def _simulate_llm(model: str) -> None:
    """The chosen model answers 429; the fallback model works (so the fallback can be shown)."""
    if active_simulation().kind == "llm_rate_limit" and model != config.FALLBACK_MODEL:
        error = rate_limit_error("Rate limit exceeded (simulated)")
        error.simulated = True  # the usage tracker never sees it -> logged here
        raise error


# --- Run report (what the UI shows under an answer) ---

@dataclass
class RunReport:
    retries: int = 0
    fallback_models: list[str] = field(default_factory=list)


_report: contextvars.ContextVar[RunReport | None] = contextvars.ContextVar("run_report", default=None)


def start_report() -> RunReport:
    """New report for the following calls of this run (shared with tool threads: same object)."""
    report = RunReport()
    _report.set(report)
    return report


# --- Tools ---

_hide_messages: contextvars.ContextVar[bool] = contextvars.ContextVar("hide_error_messages", default=False)


def hide_error_messages() -> None:
    """For this request (and its tool threads): failed tools log the error type, never the message."""
    _hide_messages.set(True)


def safe_traceback(error: BaseException) -> str:
    """Stack and type of the error and its causes, without exception messages (they can quote user input).

    Only for HTTP errors of the LLM provider its own message is added (e.g. why a 403), with keys removed.
    """
    parts: list[str] = []
    current: BaseException | None = error
    while current is not None and len(parts) < 5:
        detail = type(current).__name__
        if isinstance(current, openai.APIStatusError):
            body = current.body if isinstance(current.body, dict) else {}
            message = redact(str(body.get("message", "")))[:MAX_REASON_CHARS]
            detail += f" (HTTP {current.status_code}: {message})"
        parts.append("".join(traceback.format_tb(current.__traceback__)) + detail)
        current = current.__cause__ or (None if current.__suppress_context__ else current.__context__)
    return "\ncaused by:\n".join(parts)


def is_refusal(reason: str) -> bool:
    """The provider refused the key or the model (tool error reason); a retry does not help."""
    return "PermissionDenied" in reason or "AuthenticationError" in reason


def tool_error(tool: str, reason: str, retryable: bool) -> dict:
    return {"status": "error", "tool": tool, "reason": reason, "retryable": retryable}


def is_tool_error(result: Any) -> bool:
    return isinstance(result, dict) and result.get("status") == "error"


def call_tool[T](name: str, fn: Callable[..., T], *args: Any, timeout_s: float | None = None, **kwargs: Any) -> T | dict:
    """fn(*args, **kwargs) with a timeout; never raises. Returns the result or tool_error(...).

    fn runs in its own thread with a copy of the context (model, API key, callbacks, simulation).
    After a timeout the thread is left to finish in the background; its result is dropped.
    """
    timeout_s = config.TOOL_TIMEOUT_S if timeout_s is None else timeout_s
    outcome: dict[str, Any] = {}

    def target() -> None:
        try:
            _simulate_tool(name)
            outcome["value"] = fn(*args, **kwargs)
        except Exception as e:  # noqa: BLE001 - any tool error becomes a structured error result
            outcome["error"] = e

    start = perf_counter()
    thread = threading.Thread(target=contextvars.copy_context().run, args=(target,), daemon=True, name=f"tool-{name}")
    thread.start()
    thread.join(timeout_s)
    seconds = perf_counter() - start

    if thread.is_alive():
        kind, reason, retryable = "timeout", f"no result within {timeout_s:g} s (timeout)", True
    elif "error" in outcome:
        error = outcome["error"]
        kind = type(error).__name__
        reason = redact(f"{kind}: {error}")[:MAX_REASON_CHARS]  # before the cut, so no part of a key stays
        retryable = not isinstance(error, NOT_RETRYABLE_TOOL_ERRORS)
    else:
        return outcome["value"]

    # Provider errors can quote the input, so only their type is logged here
    error = outcome.get("error")
    from_provider = error is not None and isinstance(error.__cause__ or error, openai.APIError)
    shown = kind if from_provider or _hide_messages.get() else reason
    logger.warning("tool failed after %.1fs: %s", seconds, shown, extra={"step": name})
    if "error" in outcome:
        logger.error("traceback:\n%s", safe_traceback(outcome["error"]), extra={"step": name})
    # Error type only: the message can contain user input
    log_event("error", step=name, tool=name, error=kind, retryable=retryable, duration_s=round(seconds, 3))
    return tool_error(name, reason, retryable)


# --- LLM calls ---

def call_with_fallback[T](call: Callable[[str], T], step: str, model: str | None = None) -> T:
    """call(model_name) with one retry after a backoff, then once with config.FALLBACK_MODEL.

    Retryable errors (rate limit, timeout, connection, 5xx) are retried; other API errors go straight
    to the fallback. Raises the last openai.APIError if the fallback fails too (or there is none).
    """
    model = model or current_model()
    attempts: list[tuple[str, bool]] = [(model, False)]  # (model, is_retry)
    error: openai.APIError | None = None

    while attempts:
        name, is_retry = attempts.pop(0)
        try:
            _simulate_llm(name)
            result = call(name)
        except openai.APIError as e:
            error = e
            if getattr(e, "simulated", False):
                log_event("error", step=step, model=name, error=type(e).__name__)
            logger.warning("model=%s error=%s", name, type(e).__name__, extra={"step": step})
            if name != model:
                break  # the fallback failed too
            if not is_retry and isinstance(e, RETRYABLE_LLM_ERRORS):
                attempts.append((model, True))
            elif model != config.FALLBACK_MODEL:
                attempts.append((config.FALLBACK_MODEL, False))
            _before_next(attempts, model, step, e)
            continue
        if name != model and (report := _report.get()) is not None:
            report.fallback_models.append(name)
        return result

    assert error is not None
    raise error


def _before_next(attempts: list[tuple[str, bool]], model: str, step: str, error: Exception) -> None:
    """Log (and wait for) the next attempt."""
    if not attempts:
        return
    name, is_retry = attempts[0]
    report = _report.get()
    if is_retry:
        log_event("retry", step=step, model=model, error=type(error).__name__, trigger="auto")
        if report is not None:
            report.retries += 1
        time.sleep(config.LLM_RETRY_BACKOFF_S)
    else:
        logger.warning("falling back from %s to %s", model, name, extra={"step": step})
        log_event("fallback", step=step, model=name, from_model=model, error=type(error).__name__)
