"""Per-request settings (model, API key, logged-in user) for the core.

The API calls use_session() per paid request. Context variables reach the agent's tool threads too
(LangChain copies the context).
"""
import re
from contextvars import ContextVar
from typing import Any

from nextrole import config

_model: ContextVar[str | None] = ContextVar("model", default=None)
_api_key: ContextVar[str | None] = ContextVar("api_key", default=None)
_user_id: ContextVar[int | None] = ContextVar("user_id", default=None)
# monitoring.UsageTracker of the request, for paid calls that LangChain callbacks do not see (embeddings)
_usage_tracker: ContextVar[Any] = ContextVar("usage_tracker", default=None)


def use_session(model: str | None, api_key: str | None, user_id: int | None = None) -> None:
    _model.set(model)
    _api_key.set(api_key or None)
    _user_id.set(user_id)
    _usage_tracker.set(None)


def set_usage_tracker(tracker: Any) -> None:
    _usage_tracker.set(tracker)


def current_usage_tracker() -> Any:
    """Tracker of this request, or None (scripts, MCP server)."""
    return _usage_tracker.get()


def current_user_id() -> int | None:
    """Logged-in user of this session, or None for guests."""
    return _user_id.get()


def current_model() -> str:
    return _model.get() or config.LLM_MODEL


def has_api_key() -> bool:
    return bool(_api_key.get() or config.OPENROUTER_API_KEY)


def redact(text: str) -> str:
    """text without API keys. Use it before an error text is logged, stored or returned."""
    for key in (_api_key.get(), config.OPENROUTER_API_KEY):
        if key:
            text = text.replace(key, "***")
    return re.sub(r"\bsk-[\w-]+", "sk-***", text)


def get_api_key() -> str:
    """User key from this session, else the key from .env. Never log the result."""
    key = _api_key.get() or config.OPENROUTER_API_KEY
    if not key:
        raise RuntimeError(
            "No OpenRouter API key found. Enter your key under 'AI settings'"
            "or set OPENROUTER_API_KEY in .env."
        )
    return key
