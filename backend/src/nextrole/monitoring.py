"""Logging and token/cost tracking for LLM calls, plus structured events for the Analytics page."""
import hashlib
import json
import logging
import threading
from contextvars import ContextVar
from datetime import datetime
from logging.handlers import RotatingFileHandler
from time import perf_counter
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_core.runnables import RunnableConfig

from nextrole import config
from nextrole.runtime import current_model, current_user_id

logger = logging.getLogger("nextrole")

LOG_FORMAT = "%(asctime)s | %(levelname)s | %(step)s | %(message)s"


class _DefaultStep(logging.Filter):
    """Records without a step get "-", so the format never fails."""

    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "step"):
            record.step = "-"
        return True


def setup_logging() -> None:
    """Log to logs/nextrole.log (1 MB, 3 backups) and the console. Safe to call on every rerun."""
    if logger.handlers:
        return
    config.LOG_DIR.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(LOG_FORMAT)
    file_handler = RotatingFileHandler(
        config.LOG_DIR / "nextrole.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    for handler in (file_handler, logging.StreamHandler()):
        handler.setFormatter(formatter)
        handler.addFilter(_DefaultStep())
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


# --- Structured events (logs/events.jsonl, one JSON object per line) ---
# Only metadata: never CV text, questions, answers or tool arguments.

EVENT_TYPES = (
    "llm_call", "tool_call", "guard_block", "rate_limit", "error", "retry", "fallback", "live_update", "analysis",
    "github_issue",
)
_events_lock = threading.Lock()
# Per run of the UI script: language, target_occupation, request_id (see set_event_context).
# Context variables reach the agent's tool threads too (LangChain copies the context).
_event_context: ContextVar[dict | None] = ContextVar("event_context", default=None)


def set_event_context(**fields: str | None) -> None:
    """Replace the context for following events, e.g. set_event_context(language="Deutsch")."""
    _event_context.set(dict(fields))


def update_event_context(**fields: str | None) -> None:
    """Add fields to the context (e.g. request_id once a request passed the limits)."""
    _event_context.set({**(_event_context.get() or {}), **fields})


def user_hash(user_id: int | None) -> str:
    """sha256 of the user id, so events can be grouped per user without storing the id."""
    return "guest" if user_id is None else hashlib.sha256(str(user_id).encode()).hexdigest()


def log_event(event_type: str, **fields: Any) -> None:
    """Append one event; never raises (analytics must not break a request).

    Standard fields are always present (None if unknown); fields override the context,
    model defaults to the session model.
    """
    context = _event_context.get() or {}
    event = {
        "type": event_type,
        "timestamp": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "step": None,
        "tool": None,
        "model": current_model(),
        "input_tokens": None,
        "output_tokens": None,
        "cost": None,
        "duration_s": None,
        "language": context.get("language"),
        "target_occupation": context.get("target_occupation"),
        "request_id": context.get("request_id"),
        "user_hash": user_hash(current_user_id()),
        **fields,
    }
    try:
        line = json.dumps(event, ensure_ascii=False, default=str)
        path = config.EVENTS_FILE
        with _events_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as f:
                f.write(line + "\n")
    except (OSError, TypeError, ValueError) as e:
        logger.warning("could not write event %s: %s", event_type, e, extra={"step": "events"})


def _tool_occupation(output: Any) -> str | None:
    """Matched occupation from a get_occupation_requirements result (ToolMessage, JSON string or dict)."""
    content = getattr(output, "content", output)
    if isinstance(content, str):
        try:
            content = json.loads(content)
        except json.JSONDecodeError:
            return None
    return content.get("occupation") if isinstance(content, dict) else None


def with_step(run_config: RunnableConfig | None, step: str) -> RunnableConfig:
    """Copy of run_config with the step name in metadata (shown in the log line).

    Without run_config, LangChain still passes on the callbacks of a parent run (e.g. the agent).
    """
    new = dict(run_config or {})
    new["metadata"] = {**new.get("metadata", {}), "step": step}
    return new


def _prices(model: str) -> dict[str, float] | None:
    # OpenRouter may return a dated name, e.g. "openai/gpt-5-mini-2025-08-07"
    for name, prices in config.PRICES_PER_1M.items():
        if model == name or model.startswith(name):
            return prices
    return None


def compute_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Cost in USD; 0.0 for models without a known price."""
    prices = _prices(model)
    if prices is None:
        return 0.0
    return (input_tokens * prices["input"] + output_tokens * prices["output"]) / 1_000_000


class UsageTracker(BaseCallbackHandler):
    """Counts tokens and cost of all LLM calls it is attached to and logs one line per call."""

    def __init__(self) -> None:
        self.calls = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.cost = 0.0
        self._runs: dict[UUID, tuple[float, str, str]] = {}  # run_id -> (start, step, model)
        self._tools: dict[UUID, tuple[float, str]] = {}  # run_id -> (start, tool name)
        self._lock = threading.Lock()  # tool calls can run in parallel threads

    def totals(self) -> dict[str, float]:
        with self._lock:
            return {
                "calls": self.calls,
                "input_tokens": self.input_tokens,
                "output_tokens": self.output_tokens,
                "cost": self.cost,
            }

    def _start(self, run_id: UUID, metadata: dict | None, kwargs: dict) -> None:
        params = kwargs.get("invocation_params") or {}
        model = params.get("model") or params.get("model_name") or config.LLM_MODEL
        step = (metadata or {}).get("step", "llm")
        with self._lock:
            self._runs[run_id] = (perf_counter(), step, model)

    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, metadata=None, **kwargs: Any) -> None:
        self._start(run_id, metadata, kwargs)

    def on_llm_start(self, serialized, prompts, *, run_id: UUID, metadata=None, **kwargs: Any) -> None:
        self._start(run_id, metadata, kwargs)

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        with self._lock:
            start, step, model = self._runs.pop(run_id, (perf_counter(), "llm", config.LLM_MODEL))
        seconds = perf_counter() - start

        # Chat models put token counts in usage_metadata of the message
        usage: dict = {}
        for generations in response.generations:
            for gen in generations:
                message = getattr(gen, "message", None)
                if message is not None and message.usage_metadata:
                    usage = message.usage_metadata
        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        cost = compute_cost(model, input_tokens, output_tokens)

        with self._lock:
            self.calls += 1
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens
            self.cost += cost
        logger.info(
            "model=%s in=%d out=%d cost=$%.5f duration=%.1fs",
            model, input_tokens, output_tokens, cost, seconds,
            extra={"step": step},
        )
        log_event(
            "llm_call", step=step, model=model, input_tokens=input_tokens, output_tokens=output_tokens,
            cost=cost, duration_s=round(seconds, 3),
        )

    def add_embedding_usage(self, texts: list[str], seconds: float) -> None:
        """Count one embedding request. The embeddings client returns no token count, so it is
        estimated (about 4 characters per token)."""
        input_tokens = sum(len(text) // 4 + 1 for text in texts)
        cost = compute_cost(config.EMBEDDING_MODEL, input_tokens, 0)
        with self._lock:
            self.calls += 1
            self.input_tokens += input_tokens
            self.cost += cost
        log_event(
            "llm_call", step="match_skills", model=config.EMBEDDING_MODEL, input_tokens=input_tokens,
            output_tokens=0, cost=cost, duration_s=round(seconds, 3),
        )

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        with self._lock:
            start, step, model = self._runs.pop(run_id, (perf_counter(), "llm", config.LLM_MODEL))
        detail = self._error_detail(error)
        logger.error("model=%s error=%s: %s", model, type(error).__name__, detail, extra={"step": step})
        # Error type only: the message could quote the prompt
        log_event("error", step=step, model=model, duration_s=round(perf_counter() - start, 3),
                  error=type(error).__name__)

    def _error_detail(self, error: BaseException) -> str:
        """Message part of the LLM error log line."""
        return str(error)

    # Tool calls of the agent (the tracker is attached to the agent run). Arguments are not logged: they hold CV text.
    def on_tool_start(self, serialized, input_str, *, run_id: UUID, **kwargs: Any) -> None:
        name = (serialized or {}).get("name") or kwargs.get("name") or "tool"
        with self._lock:
            self._tools[run_id] = (perf_counter(), name)

    def on_tool_end(self, output: Any, *, run_id: UUID, **kwargs: Any) -> None:
        with self._lock:
            start, name = self._tools.pop(run_id, (perf_counter(), "tool"))
        fields = {"step": "chat", "tool": name, "duration_s": round(perf_counter() - start, 3)}
        if name == "get_occupation_requirements":
            fields["target_occupation"] = _tool_occupation(output)
        log_event("tool_call", **fields)

    def on_tool_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        with self._lock:
            start, name = self._tools.pop(run_id, (perf_counter(), "tool"))
        log_event("error", step="chat", tool=name, duration_s=round(perf_counter() - start, 3),
                  error=type(error).__name__)
