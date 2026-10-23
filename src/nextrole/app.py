"""Streamlit entry point: run with `streamlit run src/nextrole/app.py`."""
import streamlit as st

from nextrole import config
from nextrole.monitoring import UsageTracker, setup_logging
from nextrole.runtime import has_api_key, use_session

st.set_page_config(page_title="NextRole", page_icon="🧭", layout="wide")
setup_logging()

# One tracker per browser session; pages pass it to every LLM call
if "usage" not in st.session_state:
    st.session_state["usage"] = UsageTracker()

MODEL_LABELS = {model_id: label for label, model_id in config.AVAILABLE_MODELS.items()}


def on_model_change() -> None:
    # Results from another model should not be reused
    st.session_state.pop("analysis_cache", None)
    st.session_state.pop("plan_cache", None)


def show_usage(box) -> None:
    totals = st.session_state["usage"].totals()
    with box.container():
        st.markdown("**Usage this session**")
        st.caption(
            f"{totals['calls']} calls · "
            f"{totals['input_tokens'] + totals['output_tokens']:,} tokens · "
            f"${totals['cost']:.4f} of {config.SESSION_BUDGET_USD:.2f} budget"
        )


# Widgets in the entry point are shared by all pages
with st.sidebar:
    st.selectbox("Language", list(config.SUPPORTED_LANGUAGES.values()), key="language")
    st.selectbox(
        "Model",
        list(MODEL_LABELS),  # first entry is the default (config.LLM_MODEL)
        format_func=MODEL_LABELS.get,
        key="model",
        on_change=on_model_change,
    )
    with st.expander("API key"):
        st.text_input(
            "Your OpenRouter API key (optional)",
            type="password",
            key="user_api_key",
            help="Used only in this browser session. Never logged or saved.",
        )
        st.caption("Without a key here, the key from .env is used.")
    usage_box = st.empty()
show_usage(usage_box)

# Model and key for all LLM calls in this run (also inside the agent's tool threads)
use_session(st.session_state["model"], st.session_state.get("user_api_key"))

# Page paths are relative to this file
pages = [
    st.Page("ui/help.py", title="Help"),
    st.Page("ui/profile.py", title="Profile"),
    st.Page("ui/chat.py", title="Chat"),
    st.Page("ui/plan.py", title="Skill gap & plan"),
    st.Page("ui/knowledge.py", title="Knowledge base"),
    st.Page("ui/updates.py", title="Live updates"),
]
page = st.navigation(pages)
if not has_api_key() and page.title != "Help":
    st.error(
        "No OpenRouter API key found. Enter your key in the sidebar under 'API key' "
        "or set OPENROUTER_API_KEY in .env."
    )
    st.stop()
page.run()

# Update after the page ran, so this run's LLM calls are included
# (pages that call st.stop() keep the numbers from before)
show_usage(usage_box)
