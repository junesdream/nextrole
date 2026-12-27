"""Rate limit and daily LLM budget per user (tables in config.USERS_DB).

Stored in the database, so a new login, session or browser does not reset them.
"""
import sqlite3
import threading
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from langchain_core.outputs import LLMResult

from nextrole import config, sessions, users
from nextrole.limits import WINDOW_SECONDS, check_rate_limit
from nextrole.monitoring import UsageTracker

_SCHEMA = """
CREATE TABLE IF NOT EXISTS request_times (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    requested_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS daily_usage (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    cost REAL NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    PRIMARY KEY (user_id, day)
);
"""


def _connect() -> sqlite3.Connection:
    conn = users._connect()  # same database; makes sure the users table exists
    conn.executescript(_SCHEMA)
    return conn


def _now() -> float:
    return time.time()  # own function, so tests can change the time


def _day(now: float) -> str:
    return datetime.fromtimestamp(now, UTC).date().isoformat()


def _seconds_until_next_day(now: float) -> float:
    tomorrow = datetime.fromtimestamp(now, UTC).date() + timedelta(days=1)
    return datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=UTC).timestamp() - now


def _cost(conn: sqlite3.Connection, user_id: int, day: str) -> float:
    row = conn.execute("SELECT cost FROM daily_usage WHERE user_id = ? AND day = ?", (user_id, day)).fetchone()
    return row["cost"] if row else 0.0


def today_cost(user_id: int) -> float:
    """LLM cost of the user in the current UTC day (USD)."""
    with closing(_connect()) as conn:
        return _cost(conn, user_id, _day(_now()))


def check_and_record_request(user_id: int) -> tuple[str, float] | None:
    """None if the request is allowed (it is then recorded), else (reason, seconds to wait).

    reason is "budget" or "rate". Rejected requests are not recorded.
    """
    with closing(_connect()) as conn, conn:
        # Write lock before reading, so parallel requests cannot pass the limit
        conn.execute("BEGIN IMMEDIATE")
        now = _now()
        conn.execute("DELETE FROM request_times WHERE requested_at <= ?", (now - WINDOW_SECONDS,))
        if _cost(conn, user_id, _day(now)) >= config.USER_DAILY_BUDGET_USD:
            return "budget", _seconds_until_next_day(now)
        rows = conn.execute("SELECT requested_at FROM request_times WHERE user_id = ?", (user_id,)).fetchall()
        ok, wait = check_rate_limit([row["requested_at"] for row in rows], now)
        if not ok:
            return "rate", wait
        conn.execute("INSERT INTO request_times (user_id, requested_at) VALUES (?, ?)", (user_id, now))
    return None


def add_usage(user_id: int, cost: float, input_tokens: int, output_tokens: int) -> None:
    """Add to the user's totals of the current UTC day."""
    with closing(_connect()) as conn, conn:
        conn.execute(
            """INSERT INTO daily_usage (user_id, day, cost, input_tokens, output_tokens)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (user_id, day) DO UPDATE SET
                   cost = cost + excluded.cost,
                   input_tokens = input_tokens + excluded.input_tokens,
                   output_tokens = output_tokens + excluded.output_tokens""",
            (user_id, _day(_now()), cost, input_tokens, output_tokens),
        )


class UserUsageTracker(UsageTracker):
    """UsageTracker that also saves every LLM call for one user (and login), right after the call."""

    def __init__(self, user_id: int, session_id: str | None = None) -> None:
        super().__init__()
        self.user_id = user_id
        self.session_id = session_id
        self._save_lock = threading.Lock()

    def _error_detail(self, error: BaseException) -> str:
        return "(message not logged)"  # API: a provider message can quote the user's text

    def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        with self._saved():
            super().on_llm_end(response, run_id=run_id, **kwargs)

    def add_embedding_usage(self, texts: list[str], seconds: float) -> None:
        with self._saved():
            super().add_embedding_usage(texts, seconds)

    @contextmanager
    def _saved(self) -> Iterator[None]:
        """Save what the call inside adds to the totals. The lock keeps the difference to this one call."""
        with self._save_lock:
            before = self.totals()
            yield
            after = self.totals()
            add_usage(
                self.user_id,
                after["cost"] - before["cost"],
                after["input_tokens"] - before["input_tokens"],
                after["output_tokens"] - before["output_tokens"],
            )
            if self.session_id:
                sessions.add_usage(
                    self.session_id,
                    **{key: after[key] - before[key] for key in ("calls", "input_tokens", "output_tokens", "cost")},
                )
