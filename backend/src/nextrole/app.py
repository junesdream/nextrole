"""Streamlit entry point: run with `streamlit run src/nextrole/app.py`."""
import time

import streamlit as st

from nextrole import config, resilience, users
from nextrole.limits import check_rate_limit
from nextrole.monitoring import (
    UsageTracker,
    log_event,
    logger,
    set_event_context,
    setup_logging,
)
from nextrole.runtime import has_api_key, use_session

st.set_page_config(page_title="NextRole", page_icon="🧭", layout="wide")
setup_logging()

# One tracker per browser session; pages pass it to every LLM call
if "usage" not in st.session_state:
    st.session_state["usage"] = UsageTracker()

MODEL_LABELS = {model_id: label for label, model_id in config.AVAILABLE_MODELS.items()}


def apply_language(user_id: int) -> None:
    """Saved language -> sidebar selectbox. Runs before the sidebar widgets are created."""
    language = users.get_memories(user_id).get("language")
    if language:
        st.session_state["language"] = config.SUPPORTED_LANGUAGES[language]


def auth_box() -> None:
    """Sidebar: logged-in user + logout, or login / register forms (guest mode otherwise)."""
    if st.session_state.get("user_id"):
        st.markdown(f"Logged in as **{st.session_state['username']}**")
        if profile_loaded:
            st.caption("Profile loaded from your account.")
        if st.button("Log out"):
            logger.info("logout: user_id=%d", st.session_state["user_id"], extra={"step": "auth"})
            users.reset_session(st.session_state)
            use_session(st.session_state.get("model"), None, None)  # no user in the runtime context
            st.rerun()
        return

    with st.expander("Log in / Register"):
        mode = st.radio("Account", ["Log in", "Register"], horizontal=True, label_visibility="collapsed")
        with st.form("auth", clear_on_submit=True):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            confirm = st.text_input("Repeat password", type="password") if mode == "Register" else None
            submitted = st.form_submit_button(mode)
        if not submitted:
            st.caption("Guest mode: nothing is saved.")
            return
        # Max login/register attempts per minute and session (slows down password guessing)
        attempts = st.session_state.setdefault("auth_times", [])
        ok, wait = check_rate_limit(attempts, time.time())
        if not ok:
            log_event("rate_limit", step="auth", reason="auth")
            st.error(f"Too many attempts. Please wait {wait:.0f} s.")
            return
        attempts.append(time.time())
        if mode == "Register":
            if password != confirm:
                st.error("The passwords do not match.")
                return
            try:
                user = users.register(username, password)
            except ValueError as e:
                st.error(str(e))
                return
        else:
            user = users.login(username, password)
            if user is None:
                st.error(users.LOGIN_FAILED)
                return
        # Nothing from the guest session (or a previous user) carries over into the account
        users.reset_session(st.session_state)
        st.session_state["user_id"] = user.id
        st.session_state["username"] = user.username
        st.session_state["apply_language"] = True
        st.rerun()


# The saved language (after login, or saved in the chat) is applied before the widgets exist
if st.session_state.pop("apply_language", False) and st.session_state.get("user_id"):
    apply_language(st.session_state["user_id"])
# Every run while logged in: a missing profile (role, opted-in CV) comes from the account
profile_loaded = bool(
    st.session_state.get("user_id") and users.load_profile(st.session_state, st.session_state["user_id"])
)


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
    auth_box()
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
    if config.DEV_MODE:
        with st.expander("Developer: simulate failure"):
            sim_kind = st.selectbox("Failure", resilience.SIMULATION_KINDS, key="sim_kind")
            sim_tool = (
                st.selectbox("Tool", resilience.SIMULATABLE_TOOLS, key="sim_tool")
                if sim_kind in ("tool_unavailable", "timeout") else None
            )
            if sim_kind == "timeout":
                st.caption(f"The tool hangs; it fails after {config.TOOL_TIMEOUT_S} s.")
            elif sim_kind == "llm_rate_limit":
                st.caption(f"The chosen model answers 429; the fallback is {config.FALLBACK_MODEL}.")
    usage_box = st.empty()
show_usage(usage_box)

# Model and key for all LLM calls in this run (also inside the agent's tool threads)
use_session(st.session_state["model"], st.session_state.get("user_api_key"), st.session_state.get("user_id"))
# Simulated failure for this run (dev only; none otherwise)
resilience.set_simulation(st.session_state.get("sim_kind", "none"), st.session_state.get("sim_tool"))
# Fresh event context per run (no request_id from an earlier run); occupation of the last analysis if any
last_analysis = st.session_state.get("analysis")
set_event_context(
    language=st.session_state["language"],
    target_occupation=last_analysis.occupation.occupation if last_analysis else None,
)

# Page paths are relative to this file
pages = [
    st.Page("ui/help.py", title="Help"),
    st.Page("ui/profile.py", title="Profile"),
    st.Page("ui/plan.py", title="Skill gap & plan"),
    st.Page("ui/chat.py", title="Chat"),
    st.Page("ui/knowledge.py", title="Knowledge base"),
    st.Page("ui/updates.py", title="Live updates"),
]
if st.session_state.get("user_id"):
    pages.append(st.Page("ui/memory.py", title="My memory"))
pages.append(st.Page("ui/analytics.py", title="Analytics"))
page = st.navigation(pages)
# Header on every page: who is signed in
st.caption(f"👤 Signed in as {st.session_state['username']}" if st.session_state.get("user_id") else "👤 Guest")
if not has_api_key() and page.title not in ("Help", "Analytics"):  # no LLM calls there
    st.error(
        "No OpenRouter API key found. Enter your key in the sidebar under 'API key' "
        "or set OPENROUTER_API_KEY in .env."
    )
    st.stop()
page.run()

# Update after the page ran, so this run's LLM calls are included
# (pages that call st.stop() keep the numbers from before)
show_usage(usage_box)
