"""Profile page: target role and CV (pasted text or PDF upload)."""
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from nextrole import config

PREVIEW_CHARS = 300


def read_pdf(file) -> str:
    reader = PdfReader(file)
    # extract_text() can return None for pages without text (e.g. scans)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


st.title("Profile")
st.caption(
    "Your CV is sent to the LLM (via OpenRouter) only for analysis. "
    "It is stored only in this browser session and not saved on disk."
)

target_role = st.text_input(
    "Target role",
    value=st.session_state.get("target_role", ""),
    placeholder="e.g. Web developer",
)

source = st.radio("CV source", ["Paste text", "Upload PDF"], horizontal=True)

cv_text = ""
pdf_error = None
if source == "Paste text":
    cv_text = st.text_area("CV", value=st.session_state.get("cv_text", ""), height=300)
else:
    uploaded = st.file_uploader("CV (PDF)", type="pdf")
    if uploaded is not None:
        try:
            cv_text = read_pdf(uploaded)
        except PdfReadError as e:
            pdf_error = f"Could not read the PDF: {e}"

if st.button("Save profile", type="primary"):
    # Collect all problems so the user sees them at once
    errors = []
    if pdf_error:
        errors.append(pdf_error)
    if not target_role.strip():
        errors.append("Please enter a target role.")
    if not cv_text.strip():
        errors.append("The CV is empty. Paste text or upload a PDF with selectable text.")
    # Length check only: injection patterns would block normal CVs; the system prompt handles them
    elif len(cv_text) > config.MAX_CV_CHARS:
        errors.append(
            f"The CV is too long ({len(cv_text)} chars, max {config.MAX_CV_CHARS})."
        )

    if errors:
        for error in errors:
            st.error(error)
    else:
        st.session_state["cv_text"] = cv_text.strip()
        st.session_state["target_role"] = target_role.strip()
        st.success("Profile saved.")
        preview = st.session_state["cv_text"][:PREVIEW_CHARS]
        st.text(preview + ("..." if len(st.session_state["cv_text"]) > PREVIEW_CHARS else ""))
