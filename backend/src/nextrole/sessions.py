"""Server-side login sessions (table "sessions" in config.USERS_DB).

Only the SHA-256 hash of a token is stored, so the database cannot be used to log in. Tokens are never logged.
"""
import hashlib
import secrets
import sqlite3
import time
from contextlib import closing

from pydantic import Field

from nextrole import config, users

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
-- LLM usage of one login; removed with its session (logout, expiry, user deleted)
CREATE TABLE IF NOT EXISTS session_usage (
    session_id TEXT PRIMARY KEY REFERENCES sessions(token_hash) ON DELETE CASCADE,
    calls INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL,
    output_tokens INTEGER NOT NULL,
    cost REAL NOT NULL
);
"""


class SessionUser(users.User):
    """The logged-in user plus what belongs to this login only. Excluded from API responses."""

    session_id: str = Field(exclude=True)  # the token hash
    target_role: str = Field(default="", exclude=True)  # "" unless saved without "Remember my target role"


def _connect() -> sqlite3.Connection:
    conn = users._connect()  # same database; makes sure the users table exists
    conn.executescript(_SCHEMA)
    return conn


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create(user_id: int) -> str:
    """New session for the user. Returns the token; also removes expired sessions."""
    token = secrets.token_urlsafe(32)
    now = time.time()
    expires_at = now + config.SESSION_DAYS * 24 * 3600
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
        conn.execute("DELETE FROM session_roles WHERE session_id NOT IN (SELECT token_hash FROM sessions)")
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (_hash(token), user_id, expires_at),
        )
    return token


def get_user(token: str) -> SessionUser | None:
    """The user of a valid session, else None (unknown or expired token)."""
    with closing(_connect()) as conn:
        row = conn.execute(
            """SELECT users.id, users.username, sessions.token_hash AS session_id,
                      COALESCE(session_roles.target_role, '') AS target_role
               FROM sessions JOIN users ON users.id = sessions.user_id
               LEFT JOIN session_roles ON session_roles.session_id = sessions.token_hash
               WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
            (_hash(token), time.time()),
        ).fetchone()
    return SessionUser(**dict(row)) if row else None


def set_target_role(session_id: str, user_id: int, target_role: str) -> None:
    """Role for this login only; "" removes it, so the remembered role applies again."""
    with closing(_connect()) as conn, conn:
        if target_role:
            conn.execute(
                """INSERT INTO session_roles (session_id, user_id, target_role) VALUES (?, ?, ?)
                   ON CONFLICT (session_id) DO UPDATE SET target_role = excluded.target_role""",
                (session_id, user_id, target_role),
            )
        else:
            conn.execute("DELETE FROM session_roles WHERE session_id = ?", (session_id,))


def add_usage(session_id: str, calls: int, input_tokens: int, output_tokens: int, cost: float) -> None:
    """Add to the totals of this login. Nothing happens if it has ended in the meantime."""
    with closing(_connect()) as conn, conn:
        conn.execute(
            """INSERT INTO session_usage (session_id, calls, input_tokens, output_tokens, cost)
               SELECT token_hash, ?, ?, ?, ? FROM sessions WHERE token_hash = ?
               ON CONFLICT (session_id) DO UPDATE SET
                   calls = calls + excluded.calls,
                   input_tokens = input_tokens + excluded.input_tokens,
                   output_tokens = output_tokens + excluded.output_tokens,
                   cost = cost + excluded.cost""",
            (calls, input_tokens, output_tokens, cost, session_id),
        )


def usage(session_id: str) -> dict[str, float]:
    """calls, input_tokens, output_tokens and cost of this login."""
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT calls, input_tokens, output_tokens, cost FROM session_usage WHERE session_id = ?",
            (session_id,),
        ).fetchone()
    return dict(row) if row else {"calls": 0, "input_tokens": 0, "output_tokens": 0, "cost": 0.0}


def delete(token: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM session_roles WHERE session_id = ?", (_hash(token),))
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash(token),))
