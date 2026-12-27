"""Profile of the logged-in user: get, read a PDF, extract skills, save."""
from io import BytesIO
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nextrole import profiles, user_limits
from nextrole.api.limits import CurrentUser, limit_user
from nextrole.resilience import call_tool, is_tool_error
from nextrole.tools.cv_skills import extract_skills
from nextrole.ui.file_text import read_uploaded_text  # pure functions, no Streamlit

MAX_PDF_BYTES = 5 * 1024 * 1024

router = APIRouter(prefix="/profile", tags=["profile"])
Tracker = Annotated[user_limits.UserUsageTracker, Depends(limit_user)]


class ProfileUpdate(BaseModel):
    target_role: str
    cv_text: str
    skills: list[str]
    remember_role: bool = True
    remember_cv: bool = False  # opt-in; False deletes a stored CV


class CvText(BaseModel):
    cv_text: str


class Skills(BaseModel):
    skills: list[str]


@router.get("")
def get_profile(user: CurrentUser) -> profiles.Profile:
    return profiles.get_profile(user.id, user.target_role)


@router.put("")
def save_profile(update: ProfileUpdate, user: CurrentUser) -> profiles.Profile:
    try:
        profiles.save_profile(user.id, session_id=user.session_id, **update.model_dump())
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    # user.target_role is from before this save
    return profiles.get_profile(user.id, "" if update.remember_role else update.target_role.strip())


def _pdf_text(data: bytes, name: str) -> str:
    file = BytesIO(data)
    file.name = name  # used in error messages
    try:
        return read_uploaded_text(file)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    except Exception:  # noqa: BLE001 - pypdf raises various errors for damaged files
        raise HTTPException(400, "Could not read the PDF.") from None


@router.post("/pdf")
async def read_cv_pdf(request: Request, user: CurrentUser) -> CvText:
    """Text of a PDF sent as the request body. No LLM call, nothing is stored."""
    return CvText(cv_text=await pdf_body_text(request, "CV.pdf"))


async def pdf_body_text(request: Request, name: str) -> str:
    """Text of the PDF in the request body (also used for job ads in the chat)."""
    # Also keeps other websites out: this content type needs a CORS preflight
    if request.headers.get("content-type") != "application/pdf":
        raise HTTPException(415, "Please upload a PDF file.")
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > MAX_PDF_BYTES:
            raise HTTPException(413, "The PDF is too large (max 5 MB).")
    return await run_in_threadpool(_pdf_text, bytes(data), name)


@router.post("/extract")
def extract(body: CvText, tracker: Tracker) -> Skills:
    """Skills of a CV (LLM call). Does not save them."""
    if error := profiles.check_cv(body.cv_text):
        raise HTTPException(400, error)
    # Timeout and error handling as in the Streamlit analysis
    result = call_tool("extract_skills", extract_skills, body.cv_text, {"callbacks": [tracker]})
    if is_tool_error(result):
        raise HTTPException(502, "Skill extraction failed. Please try again.")
    return Skills(skills=profiles.clean_skills(result.skills))
