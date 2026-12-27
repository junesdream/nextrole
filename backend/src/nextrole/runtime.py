"""Per-session settings (model, API key, logged-in user) without importing Streamlit in the core.

The UI calls use_session() at the start of every run, the API per paid request. Context variables
reach the agent's tool threads too (LangChain copies the context), st.session_state does not.
"""
import re
from contextvars import ContextVar

from nextrole import config

_model: ContextVar[str | None] = ContextVar("model", default=None)
_api_key: ContextVar[str | None] = ContextVar("api_key", default=None)
_user_id: ContextVar[int | None] = ContextVar("user_id", default=None)


def use_session(model: str | None, api_key: str | None, user_id: int | None = None) -> None:
    _model.set(model)
    _api_key.set(api_key or None)
    _user_id.set(user_id)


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
            "No OpenRouter API key found. Enter your key in the sidebar ('API key') "
            "or set OPENROUTER_API_KEY in .env."
        )
    return key
