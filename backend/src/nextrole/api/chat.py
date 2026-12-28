"""Chat of the logged-in user: read, send, clear, export, job ad PDF and GitHub issue drafts."""
from datetime import date
from typing import Annotated, Literal

import openai
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nextrole import (
    chat_history,
    chat_turn,
    config,
    profiles,
    user_limits,
    users,
)
from nextrole.api.ai_choice import REFUSED
from nextrole.api.limits import Ai, CurrentUser, limit_user
from nextrole.api.profile import pdf_body_text
from nextrole.api.progress import Emit, step, stream, wants_stream
from nextrole.export import chat_to_json, chat_to_markdown
from nextrole.file_text import job_ad_message
from nextrole.guard import check_model_answer, check_user_input
from nextrole.integrations import github_issues
from nextrole.monitoring import log_event, logger, update_event_context
from nextrole.resilience import hide_error_messages, is_tool_error, safe_traceback

router = APIRouter(prefix="/chat", tags=["chat"])
BUSY = "Your previous message is still being answered. Please wait."


class JobAdFile(BaseModel):
    file_name: Annotated[str, Field(max_length=200)]
    text: str


class ChatRequest(BaseModel):
    message: str = ""  # may be empty if a job ad file is attached
    language: str = "en"  # code, see config.SUPPORTED_LANGUAGES
    job_ad: JobAdFile | None = None


class ChatView(BaseModel):
    target_role: str
    ready: bool  # the profile has what the chat needs
    messages: list[chat_history.Message]
    github_configured: bool
    saved_language: str | None = None  # set if the last answer saved a language preference


class IssueText(BaseModel):
    title: Annotated[str, Field(max_length=256)] = ""
    body: Annotated[str, Field(max_length=65536)]  # GitHub's limit


class JobAdText(BaseModel):
    text: str


def _view(user_id: int, session_role: str) -> ChatView:
    profile = profiles.get_profile(user_id, session_role)
    messages = chat_history.load(user_id)
    saved_language = None
    if messages and "language" in messages[-1].saved_preferences:
        saved_language = users.get_memories(user_id).get("language")
    return ChatView(
        target_role=profile.target_role,
        ready=chat_turn.is_ready(profile),
        messages=messages,
        github_configured=github_issues.is_configured(),
        saved_language=saved_language,
    )


@router.get("")
def get_chat(user: CurrentUser) -> ChatView:
    return _view(user.id, user.target_role)


def _prepare(user_id: int, session_role: str, body: ChatRequest) -> tuple[str, str]:
    """All input checks, before the limits and any LLM call. Returns (question, language name)."""
    language = config.SUPPORTED_LANGUAGES.get(body.language)
    if language is None:
        raise HTTPException(400, "Unsupported language.")
    if not chat_turn.is_ready(profiles.get_profile(user_id, session_role)):
        raise HTTPException(400, "Save your profile (target role and CV or skills) first.")
    question = body.message
    if body.job_ad:
        if not body.job_ad.text.strip():
            raise HTTPException(400, "The job ad file contains no text.")
        name = " ".join(body.job_ad.file_name.split())
        question = job_ad_message(question, name, body.job_ad.text)
    # Input guard with the job ad limit (so a pasted ad plus a question fits)
    guard = check_user_input(question, max_chars=config.MAX_AD_CHARS)
    if not guard.ok:
        raise HTTPException(400, guard.reason)
    if chat_history.user_lock(user_id).locked():
        raise HTTPException(409, BUSY)
    return question, language


def _send(
    user_id: int, session_role: str, question: str, language: str, tracker: user_limits.UserUsageTracker,
    emit: Emit | None = None,
) -> ChatView:
    lock = chat_history.user_lock(user_id)
    if not lock.acquire(blocking=False):
        raise HTTPException(409, BUSY)
    try:
        update_event_context(language=language)
        hide_error_messages()
        reply = chat_turn.answer(
            user_id,
            chat_history.load(user_id),
            question,
            language,
            profiles.get_profile(user_id, session_role),
            tracker,
            on_tool=(lambda call_id, name, state: step(emit, name, state, step_id=call_id)) if emit else None,
        )
        verdict = check_model_answer(reply.content)  # injection in a language without patterns
        if not verdict.ok:
            raise HTTPException(400, verdict.reason)
        # Stored only together with the answer: after an error the user sends the message again
        chat_history.append(user_id, [chat_history.Message(role="user", content=question), reply])
        return _view(user_id, session_role)
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001 - logged without message content, generic answer
        logger.error("chat failed:\n%s", safe_traceback(e), extra={"step": "chat"})
        log_event("error", step="chat", error=type(e).__name__)
        if isinstance(e.__cause__, (openai.AuthenticationError, openai.PermissionDeniedError)):
            raise HTTPException(502, REFUSED) from None
        raise HTTPException(502, "Sorry, the answer could not be created. Please try again.") from None
    finally:
        lock.release()


@router.post("")
async def send_message(body: ChatRequest, request: Request, user: CurrentUser, ai: Ai) -> ChatView:
    question, language = await run_in_threadpool(_prepare, user.id, user.target_role, body)
    tracker = await limit_user(user, ai)  # rejected input does not count for the limits
    args = (user.id, user.target_role, question, language, tracker)
    if wants_stream(request):
        return stream(lambda emit: _send(*args, emit))
    return await run_in_threadpool(_send, *args)


@router.delete("", status_code=204)
def clear_chat(user: CurrentUser) -> None:
    lock = chat_history.user_lock(user.id)
    if not lock.acquire(blocking=False):
        raise HTTPException(409, BUSY)
    try:
        chat_history.clear(user.id)
    finally:
        lock.release()


@router.get("/export/{fmt}")
def export_chat(fmt: Literal["json", "md"], user: CurrentUser) -> Response:
    messages = [m.model_dump(mode="json") for m in chat_history.load(user.id)]
    if not messages:
        raise HTTPException(404, "The chat is empty.")
    role = profiles.get_profile(user.id, user.target_role).target_role
    if fmt == "json":
        content, media_type = chat_to_json(messages, role), "application/json"
    else:
        content, media_type = chat_to_markdown(messages, role), "text/markdown"
    name = f"nextrole-chat-{date.today().isoformat()}.{fmt}"
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.post("/pdf")
async def read_job_ad_pdf(request: Request, user: CurrentUser) -> JobAdText:
    """Text of a job ad PDF. No LLM call, nothing is stored."""
    return JobAdText(text=await pdf_body_text(request, "Job-ad.pdf"))


def _proposal(user_id: int, proposal_id: str) -> chat_history.IssueProposal:
    proposal = chat_history.find_proposal(user_id, proposal_id)
    if proposal is None:
        raise HTTPException(404, "This issue draft is not in your chat.")
    return proposal


@router.post("/issues/{proposal_id}")
def create_issue(proposal_id: str, body: IssueText, user: CurrentUser) -> ChatView:
    """Called after the user confirmed the preview. Never creates the same issue twice."""
    if not github_issues.is_configured():
        raise HTTPException(400, "GitHub issues are off on this server.")
    proposal = _proposal(user.id, proposal_id)
    if proposal.cancelled:
        raise HTTPException(409, "This draft was cancelled.")
    if proposal.issue is None:
        result = github_issues.create_issue_safely(body.title.strip() or proposal.title, body.body, proposal.key)
        if is_tool_error(result):
            log_event("error", step=github_issues.TOOL, error="issue_not_created")
            raise HTTPException(502, f"Could not create the issue: {github_issues.error_message(result)}")
        chat_history.update_proposal(user.id, proposal_id, issue=result)
    return _view(user.id, user.target_role)


@router.delete("/issues/{proposal_id}")
def cancel_issue(proposal_id: str, user: CurrentUser) -> ChatView:
    if _proposal(user.id, proposal_id).issue is None:
        chat_history.update_proposal(user.id, proposal_id, cancelled=True)
    return _view(user.id, user.target_role)
