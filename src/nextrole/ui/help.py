"""Help page: what NextRole does and how to use it."""
import streamlit as st

from nextrole import config
from nextrole.ui import EXAMPLE_QUESTIONS

st.title("🧭 Welcome to NextRole")
st.markdown(
    "NextRole helps career changers move into IT. It reads your CV, finds your skills, "
    "compares them with real IT job ads and shows what is missing, with a learning plan "
    "and the job ads behind every step."
)

st.header("How it works")
steps = [
    ("1. Profile", "Paste your CV or upload a PDF and enter your target role, e.g. *Web developer*."),
        (
        "2. Skill gap & plan",
        (
            "Click **Analyze my profile**: see your matching occupation, the skills you "
            "have and miss, and a learning plan you can download."
        ),
    ),
    ("3. Chat", "Ask the career coach follow-up questions. It uses tools and cites job ads by ad_id."),
    ("4. Knowledge base", "Search the job ads yourself and see each step of the RAG search."),
    (
        "5. Live updates",
        "Load current IT job ads from Arbeitnow, schedule updates and get a digest of new ads for your role.",
    ),
]
for title, text in steps:
    with st.container(border=True):
        st.markdown(f"**{title}**")
        st.markdown(text)

st.header("Example questions")
st.markdown("\n".join(f"- {q}" for q in EXAMPLE_QUESTIONS))
languages = ", ".join(config.SUPPORTED_LANGUAGES.values())
st.caption(f"You can ask in {languages}. Choose the answer language in the sidebar.")

st.header("Good to know")
st.markdown(
    "- **Data:** the knowledge base uses synthetic English job ads (JobSet, CC BY 4.0), "
    "IT subset of 1,248 ads. Use the results for learning and career orientation only, "
    "not for automated hiring decisions.\n"
    "- **Privacy:** your CV is sent to the LLM (via OpenRouter) only for analysis. It is stored "
    "only in this browser session and not saved on disk. Your own API key is never logged or saved.\n"
    f"- **Limits:** max {config.RATE_LIMIT_PER_MINUTE} requests per minute and a budget of "
    f"USD {config.SESSION_BUDGET_USD:.2f} per session."
)
