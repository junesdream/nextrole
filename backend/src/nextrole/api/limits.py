"""Per-user limits for endpoints that call an LLM, and GET /usage."""
import math
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nextrole import config, sessions, user_limits
from nextrole.api.ai_choice import AiChoice, ai_choice
from nextrole.api.auth import get_current_user
from nextrole.monitoring import log_event, update_event_context
from nextrole.runtime import has_api_key, set_usage_tracker, use_session

router = APIRouter(tags=["usage"])
NO_API_KEY = (
    "This action needs a paid AI service, and no OpenRouter API key is configured on the server. "
    "Add your own key under AI settings."
)

CurrentUser = Annotated[sessions.SessionUser, Depends(get_current_user)]
Ai = Annotated[AiChoice, Depends(ai_choice)]


class Usage(BaseModel):
    cost_usd: float
    budget_usd: float
    remaining_usd: float


async def limit_user(user: CurrentUser, ai: Ai) -> user_limits.UserUsageTracker:
    """Dependency for LLM endpoints: 401 without login, 503 without API key, 429 if a limit is reached.

    Sets model and key of this request for all following LLM and embedding calls. The limits
    also apply with the user's own key.
    Returns the tracker of the user; pass it as a callback to every LLM call.
    async, because context variables set in a sync dependency do not reach the endpoint.
    """
    use_session(ai.model, ai.api_key, user.id)  # events get the user hash
    if not has_api_key():
        raise HTTPException(503, NO_API_KEY)  # does not count as a request
    blocked = await run_in_threadpool(user_limits.check_and_record_request, user.id)
    if blocked:
        reason, wait = blocked
        seconds = math.ceil(wait)
        log_event("rate_limit", step="limits", reason=reason)
        if reason == "budget":
            message = (
                f"Your daily budget of USD {config.USER_DAILY_BUDGET_USD:.2f} is used up. "
                "It resets at 00:00 UTC."
            )
        else:
            message = (
                f"Too many requests: max {config.RATE_LIMIT_PER_MINUTE} per minute. "
                f"Please wait {seconds} s."
            )
        raise HTTPException(429, message, headers={"Retry-After": str(seconds)})
    update_event_context(request_id=uuid4().hex)
    tracker = user_limits.UserUsageTracker(user.id, user.session_id)
    set_usage_tracker(tracker)  # embedding calls count towards the budget too
    return tracker


class SessionUsage(BaseModel):
    calls: int
    input_tokens: int
    output_tokens: int
    cost_usd: float


@router.get("/usage/session")
def session_usage(user: CurrentUser) -> SessionUsage:
    """LLM calls, tokens and cost since this login; does not count as a request."""
    totals = sessions.usage(user.session_id)
    return SessionUsage(cost_usd=totals.pop("cost"), **totals)


@router.get("/usage")
def usage(user: CurrentUser) -> Usage:
    """Today's cost and budget; does not count as a request."""
    cost = user_limits.today_cost(user.id)
    budget = config.USER_DAILY_BUDGET_USD
    return Usage(cost_usd=cost, budget_usd=budget, remaining_usd=max(budget - cost, 0.0))
