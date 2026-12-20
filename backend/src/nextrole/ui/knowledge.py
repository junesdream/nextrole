"""Knowledge base page: what is in Chroma, and a search that shows the RAG steps."""
import time

import pandas as pd
import streamlit as st

from nextrole import config
from nextrole.guard import check_user_input
from nextrole.limits import check_request
from nextrole.monitoring import log_event
from nextrole.rag import retriever
from nextrole.rag.query_translation import multi_query_search
from nextrole.text_utils import shorten_preview

COLLECTIONS = [
    config.COLLECTION_JOBS,
    config.COLLECTION_JOBS_FULL,
    config.COLLECTION_SKILLS,
    config.COLLECTION_OCCUPATIONS,
    config.COLLECTION_LIVE,
]
JOB_COLLECTIONS = {config.COLLECTION_JOBS, config.COLLECTION_JOBS_FULL, config.COLLECTION_LIVE}
# Chunking A/B: same question on full ads and on chunks
AB_COLLECTIONS = {"A: full ads": config.COLLECTION_JOBS_FULL, "B: chunks 1000/200": config.COLLECTION_JOBS}
SNIPPET_CHARS = 300
ALL = "All"
METHOD_HYBRID = "Hybrid (BM25 + vector, RRF) · score = RRF, bigger = better"
METHOD_VECTOR = "Vector · score = distance, smaller = more similar"


@st.cache_data(show_spinner=False, ttl=60)  # live_postings grows with live updates
def collection_counts() -> dict[str, int]:
    """Document count per Chroma collection (local, no API call)."""
    return {name: retriever.get_store(name)._collection.count() for name in COLLECTIONS}


@st.cache_data(show_spinner=False)
def occupation_table() -> pd.DataFrame:
    """esco_label and ad_count from the occupations collection metadata."""
    data = retriever.get_store(config.COLLECTION_OCCUPATIONS).get(include=["metadatas"])
    rows = [{"Occupation": m["esco_label"], "Ads": m["ad_count"]} for m in data["metadatas"]]
    if not rows:
        return pd.DataFrame(columns=["Occupation", "Ads"])
    return pd.DataFrame(rows).sort_values("Ads", ascending=False)


def show_hits(hits: list, hybrid: bool) -> None:
    st.caption(f"Method: {METHOD_HYBRID if hybrid else METHOD_VECTOR}")
    if not hits:
        st.info("No hits found.")
    for doc, score in hits:
        with st.container(border=True):
            st.markdown(f"**{hit_label(doc.metadata)}** · score {score:.3f}")
            preview, shortened = shorten_preview(doc.page_content, SNIPPET_CHARS)
            st.caption(preview)
            if shortened:
                with st.expander("Show full text"):
                    st.caption(doc.page_content)


def hit_label(metadata: dict) -> str:
    # Live ads (Arbeitnow): source, linked title and the voted esco_label
    if metadata.get("source") == "arbeitnow":
        return f"Arbeitnow · [{metadata['title']}]({metadata['url']}) · {metadata['esco_label']}"
    # job_postings/occupations have esco_label, skills have skill
    label = metadata.get("esco_label") or metadata.get("skill", "-")
    if "ad_id" in metadata:
        label = f"JobSet · Ad {metadata['ad_id']} · {label}"
    return label


st.title("Knowledge base")

# --- 1. What is in the knowledge base ---
st.header("What is in the knowledge base")
st.markdown(
    "**Dataset:** [Crisp-Unimib/JobSet](https://huggingface.co/datasets/Crisp-Unimib/JobSet) – "
    "synthetic English job ads with ESCO skills (CC BY 4.0). "
    "NextRole uses the IT subset of **1,248 ads**."
)
st.caption(
    "Note: the data is synthetic. It is for learning and career orientation only, "
    "not for automated hiring decisions."
)

counts = collection_counts()
cols = st.columns(len(COLLECTIONS))
for col, name in zip(cols, COLLECTIONS):
    col.metric(name, f"{counts[name]:,}")
if not counts[config.COLLECTION_JOBS_FULL]:
    st.caption(
        f"`{config.COLLECTION_JOBS_FULL}` is empty (needed for the A/B comparison). "
        "Build it with `uv run python -m nextrole.pipeline.ingest --only-full`."
    )
if not any(counts.values()):
    st.warning("The knowledge base is empty. Build it with `uv run python -m nextrole.pipeline.ingest`.")

occupations = occupation_table()
with st.expander(f"Occupations ({len(occupations)})", expanded=True):
    st.dataframe(occupations, hide_index=True, width="stretch")

# --- 2. Search the knowledge base ---
st.header("Search the knowledge base")
languages = ", ".join(config.SUPPORTED_LANGUAGES.values())
question = st.text_input(
    "Question",
    placeholder="e.g. Welche Skills brauche ich als Webentwickler?",
    help=f"Any supported language: {languages}",
)

compare = st.checkbox("Compare chunking A/B", help="Search full ads (A) and chunks (B) side by side.")
hybrid = st.checkbox(
    "Hybrid search (BM25 + vector)",
    value=config.USE_HYBRID_FOR_KNOWLEDGE,
    help="Keyword search (BM25) and vector search, merged with Reciprocal Rank Fusion.",
)
cols = st.columns(3)
collection = cols[0].selectbox("Collection", COLLECTIONS, disabled=compare)
label_filter = ALL
if compare or collection in JOB_COLLECTIONS:
    # Filter only makes sense for job ads (they have esco_label per document)
    label_filter = cols[1].selectbox("Occupation filter", [ALL, *occupations["Occupation"]])
k = cols[2].slider("Results (k)", 3, 10, 4)

search = st.button("Search", type="primary")
guard = check_user_input(question) if search else None
limit_ok, limit_reason = (
    check_request(st.session_state.setdefault("request_times", []), st.session_state["usage"], time.time())
    if guard and guard.ok
    else (True, None)
)
if guard and not guard.ok:
    st.warning(guard.reason)
elif not limit_ok:
    st.warning(limit_reason)
elif search:
    metadata_filter = None if label_filter == ALL else {"esco_label": label_filter}
    run_config = {"callbacks": [st.session_state["usage"]]}
    if compare:
        # Each side runs its own search (incl. query translation)
        try:
            with st.spinner("Searching full ads and chunks..."):
                results = {
                    name: multi_query_search(coll, question, k, metadata_filter, run_config=run_config, hybrid=hybrid)
                    for name, coll in AB_COLLECTIONS.items()
                }
        except (RuntimeError, ValueError) as e:
            log_event("error", step="knowledge", error=type(e).__name__)
            st.error(f"Sorry, the search failed: {e}")
        else:
            st.caption("Full ads and chunks have different score ranges, "
                       "so compare the hits, not the scores across columns.")
            for col, (name, (plan, hits)) in zip(st.columns(2), results.items()):
                with col:
                    st.subheader(name)
                    st.caption(f"English query: {plan.english_query}")
                    show_hits(hits, hybrid)
    else:
        try:
            with st.spinner("Searching..."):
                plan, hits = multi_query_search(
                    collection, question, k, metadata_filter, run_config=run_config, hybrid=hybrid
                )
        except (RuntimeError, ValueError) as e:
            log_event("error", step="knowledge", error=type(e).__name__)
            st.error(f"Sorry, the search failed: {e}")
        else:
            # Show the RAG process step by step
            st.markdown(f"**1. Question:** {question}")
            st.markdown(f"**2. Detected language:** {config.SUPPORTED_LANGUAGES[plan.language]} (`{plan.language}`)")
            st.markdown(f"**3. English query:** {plan.english_query}")
            st.markdown("**4. Variants:**")
            st.markdown("\n".join(f"- {v}" for v in plan.variants))
            st.markdown(f"**5. Hits:** {len(hits)}")
            show_hits(hits, hybrid)
