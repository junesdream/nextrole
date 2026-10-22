"""Streamlit entry point: run with `streamlit run src/nextrole/app.py`."""
import streamlit as st

from nextrole import config

st.set_page_config(page_title="NextRole", page_icon="🧭", layout="wide")

# Widgets in the entry point are shared by all pages
with st.sidebar:
    st.selectbox("Language", list(config.SUPPORTED_LANGUAGES.values()), key="language")

# Page paths are relative to this file
pages = [
    st.Page("ui/profile.py", title="Profile"),
    st.Page("ui/chat.py", title="Chat"),
    st.Page("ui/plan.py", title="Skill gap & plan"),
    st.Page("ui/knowledge.py", title="Knowledge base"),
]
st.navigation(pages).run()
