"""Unit tests for rate limit and session budget (no API calls)."""
import pytest

from nextrole import config
from nextrole.limits import check_budget, check_rate_limit, check_request
from nextrole.monitoring import UsageTracker

LIMIT = config.RATE_LIMIT_PER_MINUTE


def tracker_with_cost(cost: float) -> UsageTracker:
    tracker = UsageTracker()
    tracker.cost = cost
    return tracker


def test_first_five_requests_are_allowed():
    timestamps: list[float] = []
    for i in range(LIMIT):
        ok, _ = check_request(timestamps, UsageTracker(), now=1000.0 + i)
        assert ok
    assert len(timestamps) == LIMIT


def test_sixth_request_in_one_minute_is_blocked():
    timestamps = [1000.0 + i for i in range(LIMIT)]
    ok, wait = check_rate_limit(timestamps, now=1010.0)
    assert not ok
    # Oldest request (1000) leaves the window at 1060
    assert wait == pytest.approx(50.0)


def test_blocked_request_is_not_recorded():
    timestamps = [1000.0 + i for i in range(LIMIT)]
    ok, reason = check_request(timestamps, UsageTracker(), now=1010.0)
    assert not ok
    assert "wait" in reason
    assert len(timestamps) == LIMIT


def test_allowed_again_after_60_seconds():
    timestamps = [1000.0 + i for i in range(LIMIT)]
    ok, wait = check_rate_limit(timestamps, now=1060.0)
    assert ok
    assert wait == 0.0


def test_old_timestamps_are_removed():
    timestamps = [1000.0 + i for i in range(LIMIT)]
    ok, _ = check_request(timestamps, UsageTracker(), now=2000.0)
    assert ok
    assert timestamps == [2000.0]


def test_budget_ok_below_limit():
    assert check_budget(tracker_with_cost(config.SESSION_BUDGET_USD - 0.01))


def test_budget_blocked_at_limit():
    assert not check_budget(tracker_with_cost(config.SESSION_BUDGET_USD))


def test_request_blocked_when_budget_used_up():
    timestamps: list[float] = []
    ok, reason = check_request(timestamps, tracker_with_cost(1.0), now=1000.0)
    assert not ok
    assert "budget" in reason
    assert timestamps == []
