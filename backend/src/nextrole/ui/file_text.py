"""Text from uploaded files (CV on the profile page, job ad in the chat); pure functions, no Streamlit, so tests can import it."""
import re

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from nextrole.tools.job_ad import JOB_AD_PREFIX

# Sent when the user uploads a job ad without typing a question
DEFAULT_JOB_AD_QUESTION = "What do I still need to learn for this job ad?"


def read_pdf(file) -> str:
    reader = PdfReader(file)
    # extract_text() can return None for pages without text (e.g. scans)
    return "\n".join(page.extract_text() or "" for page in reader.pages)


def read_uploaded_text(file) -> str:
    """Text of an uploaded PDF or TXT file (needs .name and file reading). Raises ValueError if unreadable or empty."""
    name = file.name
    if name.lower().endswith(".pdf"):
        try:
            text = read_pdf(file)
        except PdfReadError as e:
            raise ValueError(f"Could not read the PDF {name}: {e}") from e
        hint = " Use a PDF with selectable text (scans and screenshots have none)."
    else:
        try:
            text = file.read().decode("utf-8")
        except UnicodeDecodeError as e:
            raise ValueError(f"Could not read {name}: the file is not UTF-8 text.") from e
        hint = ""
    if not text.strip():
        raise ValueError(f"{name} contains no text.{hint}")
    return text


def job_ad_message(question: str, file_name: str, file_text: str) -> str:
    """Chat message with an uploaded job ad: the user's question first (default if empty), then the file text."""
    question = question.strip() or DEFAULT_JOB_AD_QUESTION
    return f"{question}\n\n{JOB_AD_PREFIX} {file_name}):\n{file_text.strip()}"


_JOB_AD_MESSAGE_RE = re.compile(
    r"(?P<question>.*?)\n\n" + re.escape(JOB_AD_PREFIX) + r" (?P<name>[^\n]*)\):\n(?P<ad>.*)", re.DOTALL
)


def split_job_ad_message(text: str) -> tuple[str, str | None, str | None]:
    """(question, file name, ad text) of a job_ad_message; (text, None, None) for any other message."""
    match = _JOB_AD_MESSAGE_RE.fullmatch(text)
    if not match:
        return text, None, None
    return match["question"], match["name"], match["ad"]
