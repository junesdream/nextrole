"""Streamlit entry point: run with `streamlit run src/nextrole/app.py`."""
import streamlit as st

from nextrole import config
from nextrole.monitoring import UsageTracker, setup_logging

st.set_page_config(page_title="NextRole", page_icon="🧭", layout="wide")
setup_logging()

# One tracker per browser session; pages pass it to every LLM call
if "usage" not in st.session_state:
    st.session_state["usage"] = UsageTracker()


def show_usage(box) -> None:
    totals = st.session_state["usage"].totals()
    with box.container():
        st.markdown("**Usage this session**")
        st.caption(
            f"{totals['calls']} calls · "
            f"{totals['input_tokens'] + totals['output_tokens']:,} tokens · "
            f"${totals['cost']:.4f}"
        )


# Widgets in the entry point are shared by all pages
with st.sidebar:
    st.selectbox("Language", list(config.SUPPORTED_LANGUAGES.values()), key="language")
    usage_box = st.empty()
show_usage(usage_box)

# Page paths are relative to this file
pages = [
    st.Page("ui/profile.py", title="Profile"),
    st.Page("ui/chat.py", title="Chat"),
    st.Page("ui/plan.py", title="Skill gap & plan"),
    st.Page("ui/knowledge.py", title="Knowledge base"),
]
st.navigation(pages).run()

# Update after the page ran, so this run's LLM calls are included
# (pages that call st.stop() keep the numbers from before)
show_usage(usage_box)
