"""Logging and token/cost tracking for LLM calls."""
import logging
import threading
from logging.handlers import RotatingFileHandler
from time import perf_counter
from typing import Any
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.outputs import LLMResult
from langchain_core.runnables import RunnableConfig

from nextrole import config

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

    def on_llm_error(self, error: BaseException, *, run_id: UUID, **kwargs: Any) -> None:
        with self._lock:
            _, step, model = self._runs.pop(run_id, (0.0, "llm", config.LLM_MODEL))
        logger.error("model=%s error=%s: %s", model, type(error).__name__, error, extra={"step": step})
