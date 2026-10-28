"""Profile page: target role and CV (pasted text or PDF upload)."""
import streamlit as st
from pypdf import PdfReader
from pypdf.errors import PdfReadError

from nextrole import config, users

PREVIEW_CHARS = 300


def read_pdf(file) -> str:
    reader = PdfReader(file)
    # extract_text() can return None for pages without text (e.g. scans)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


st.title("Profile")
user_id = st.session_state.get("user_id")
st.caption(
    "Your CV is sent to the LLM (via OpenRouter) only for analysis. "
    "It is stored only in this browser session and not saved on disk"
    + (", unless you tick 'Remember my CV' below." if user_id else ".")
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

remember_role = remember_cv = False
if user_id:
    stored_cv = users.has_stored_cv(user_id)
    # Stable key, set once: a changing default would reset the widget and lose the user's click
    if "remember_cv" not in st.session_state:
        st.session_state["remember_cv"] = stored_cv
    remember_role = st.checkbox("Remember my target role", value=True)
    remember_cv = st.checkbox(
        "Remember my CV",
        key="remember_cv",
        help="Opt-in: the CV text is saved in the local NextRole database until you untick this "
        "or delete it on 'My memory'. Unticked: a saved CV is deleted.",
    )
    # Filled after "Save profile" below, so it shows the state after this save
    cv_status = st.empty()

if st.button("Save profile", type="primary"):
    # Collect all problems so the user sees them at once
    errors = []
    if pdf_error:
        errors.append(pdf_error)
    if not target_role.strip():
        errors.append("Please enter a target role.")
    else:
        # Same check as a remembered target role (length + input guard), also for guests
        try:
            users.validate_memory("target_role", target_role)
        except ValueError as e:
            errors.append(f"Target role not accepted: {e}")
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
        if user_id:
            try:
                users.save_profile(user_id, target_role, cv_text, remember_role, remember_cv)
            except ValueError as e:
                st.warning(f"Profile saved for this session, but not remembered: {e}")
        st.success("Profile saved." + (
            "" if not user_id else " Your CV is stored in your account." if remember_cv
            else " Your CV is not stored in your account."
        ))
        preview = st.session_state["cv_text"][:PREVIEW_CHARS]
        st.text(preview + ("..." if len(st.session_state["cv_text"]) > PREVIEW_CHARS else ""))

if user_id:
    cv_status.caption(
        "Your account has a stored CV; it is loaded automatically after login."
        if users.has_stored_cv(user_id) else "No CV is stored in your account."
    )
