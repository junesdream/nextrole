"""Streamlit pages and shared UI constants."""
import streamlit as st

from nextrole import users

# Shown on the help page and as buttons in an empty chat
EXAMPLE_QUESTIONS = [
    "What am I missing for my target role?",
    "Which 3 skills should I learn first?",
    "Show me job ads that fit my profile.",
]


def require_profile() -> None:
    """Stop the page with a hint if the profile (target role + CV) is missing."""
    if st.session_state.get("cv_text") and st.session_state.get("target_role"):
        return
    st.info("Please save your profile first")
    user_id = st.session_state.get("user_id")
    if user_id and not users.has_stored_cv(user_id):
        st.caption("Tick 'Remember my CV' on the Profile page to skip this next time.")
    st.stop()
