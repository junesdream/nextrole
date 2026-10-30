"""Chat upload of a job ad: user message from question + file text, and reading the file (no Streamlit, no API calls)."""
import io

import pytest
from pypdf import PdfWriter

from nextrole.tools.job_ad import is_job_ad_message
from nextrole.ui.file_text import (
    DEFAULT_JOB_AD_QUESTION,
    job_ad_message,
    read_uploaded_text,
    split_job_ad_message,
)

AD = "Junior Web Developer\nMust have: JavaScript, HTML."


class Upload(io.BytesIO):
    """Stand-in for Streamlit's UploadedFile: bytes plus a file name."""

    def __init__(self, name: str, data: bytes) -> None:
        super().__init__(data)
        self.name = name


def blank_pdf() -> bytes:
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


# --- job_ad_message ---

def test_message_has_question_then_file_text():
    message = job_ad_message("What do I need?", "ad.pdf", AD)
    assert message == f"What do I need?\n\nJob ad (from ad.pdf):\n{AD}"


def test_question_and_text_are_stripped():
    message = job_ad_message("  What do I need?  ", "ad.txt", f"\n\n{AD}\n  ")
    assert message == f"What do I need?\n\nJob ad (from ad.txt):\n{AD}"


@pytest.mark.parametrize("question", ["", "   "])
def test_empty_question_gets_the_default_question(question):
    assert job_ad_message(question, "ad.txt", AD) == f"{DEFAULT_JOB_AD_QUESTION}\n\nJob ad (from ad.txt):\n{AD}"


def test_built_message_is_detected_as_job_ad():
    assert is_job_ad_message(job_ad_message("Was fehlt mir?", "stelle.pdf", AD))
    assert is_job_ad_message(job_ad_message("", "stelle.pdf", AD))


# --- split_job_ad_message (chat history: question + ad in an expander) ---

def test_split_returns_question_file_name_and_ad():
    message = job_ad_message("What do I need?", "Stelle (Berlin).pdf", AD)
    assert split_job_ad_message(message) == ("What do I need?", "Stelle (Berlin).pdf", AD)


def test_split_without_question_returns_the_default_question():
    question, name, ad = split_job_ad_message(job_ad_message("", "ad.txt", AD))
    assert (question, name, ad) == (DEFAULT_JOB_AD_QUESTION, "ad.txt", AD)


def test_split_of_a_normal_message_returns_it_unchanged():
    assert split_job_ad_message("What am I missing?") == ("What am I missing?", None, None)


# --- read_uploaded_text ---

def test_txt_file_is_read():
    assert read_uploaded_text(Upload("ad.txt", AD.encode("utf-8"))) == AD


def test_empty_txt_file_is_rejected():
    with pytest.raises(ValueError, match="ad.txt contains no text"):
        read_uploaded_text(Upload("ad.txt", b"  \n"))


def test_non_utf8_txt_file_is_rejected():
    with pytest.raises(ValueError, match="not UTF-8"):
        read_uploaded_text(Upload("ad.txt", b"\xff\xfe\x00bad"))


def test_pdf_without_text_is_rejected():
    with pytest.raises(ValueError, match="ad.pdf contains no text. Use a PDF with selectable text"):
        read_uploaded_text(Upload("ad.pdf", blank_pdf()))


def test_unreadable_pdf_is_rejected():
    with pytest.raises(ValueError, match="Could not read the PDF broken.pdf"):
        read_uploaded_text(Upload("broken.pdf", b"this is not a pdf"))
