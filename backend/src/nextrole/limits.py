"""Rate limit and session budget checks (pure functions, no Streamlit)."""
from uuid import uuid4

from nextrole import config
from nextrole.monitoring import UsageTracker, log_event, update_event_context

WINDOW_SECONDS = 60


def check_rate_limit(
    timestamps: list[float], now: float, limit: int = config.RATE_LIMIT_PER_MINUTE
) -> tuple[bool, float]:
    """Max `limit` requests in the last 60 s. Returns (ok, seconds to wait)."""
    recent = [t for t in timestamps if now - t < WINDOW_SECONDS]
    if len(recent) < limit:
        return True, 0.0
    # Wait until the oldest request in the window is 60 s old
    return False, WINDOW_SECONDS - (now - min(recent))


def check_budget(tracker: UsageTracker, budget: float = config.SESSION_BUDGET_USD) -> bool:
    """True while the session cost is below the budget."""
    return tracker.totals()["cost"] < budget


def check_request(
    timestamps: list[float], tracker: UsageTracker, now: float
) -> tuple[bool, str | None]:
    """Both checks before a user request; records the request if it is allowed.

    timestamps is changed in place (old entries removed, now added).
    """
    if not check_budget(tracker):
        log_event("rate_limit", step="limits", reason="budget")
        # "USD" instead of "$": two "$" signs would render as LaTeX in Streamlit
        return False, (
            f"The session budget of USD {config.SESSION_BUDGET_USD:.2f} is used up "
            f"(USD {tracker.totals()['cost']:.4f}). Start a new session to continue."
        )
    ok, wait = check_rate_limit(timestamps, now)
    if not ok:
        log_event("rate_limit", step="limits", reason="rate")
        return False, (
            f"Too many requests: max {config.RATE_LIMIT_PER_MINUTE} per minute. "
            f"Please wait {wait:.0f} s."
        )
    timestamps[:] = [t for t in timestamps if now - t < WINDOW_SECONDS] + [now]
    # Following events of this run belong to this request (Analytics: requests, cost per answer)
    update_event_context(request_id=uuid4().hex)
    return True, None
