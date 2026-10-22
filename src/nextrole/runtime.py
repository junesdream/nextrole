"""Per-session LLM settings (model, API key) without importing Streamlit in the core.

The UI calls use_session() at the start of every run. Context variables reach the
agent's tool threads too (LangChain copies the context), st.session_state does not.
"""
from contextvars import ContextVar

from nextrole import config

_model: ContextVar[str | None] = ContextVar("model", default=None)
_api_key: ContextVar[str | None] = ContextVar("api_key", default=None)


def use_session(model: str | None, api_key: str | None) -> None:
    _model.set(model)
    _api_key.set(api_key or None)


def current_model() -> str:
    return _model.get() or config.LLM_MODEL


def has_api_key() -> bool:
    return bool(_api_key.get() or config.OPENROUTER_API_KEY)


def get_api_key() -> str:
    """User key from this session, else the key from .env. Never log the result."""
    key = _api_key.get() or config.OPENROUTER_API_KEY
    if not key:
        raise RuntimeError(
            "No OpenRouter API key found. Enter your key in the sidebar ('API key') "
            "or set OPENROUTER_API_KEY in .env."
        )
    return key
