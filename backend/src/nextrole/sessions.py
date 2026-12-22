"""Server-side login sessions (table "sessions" in config.USERS_DB).

Only the SHA-256 hash of a token is stored, so the database cannot be used to log in. Tokens are never logged.
"""
import hashlib
import secrets
import sqlite3
import time
from contextlib import closing

from nextrole import config, users

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at REAL NOT NULL
);
"""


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
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, expires_at) VALUES (?, ?, ?)",
            (_hash(token), user_id, expires_at),
        )
    return token


def get_user(token: str) -> users.User | None:
    """The user of a valid session, else None (unknown or expired token)."""
    with closing(_connect()) as conn:
        row = conn.execute(
            """SELECT users.id, users.username FROM sessions JOIN users ON users.id = sessions.user_id
               WHERE sessions.token_hash = ? AND sessions.expires_at > ?""",
            (_hash(token), time.time()),
        ).fetchone()
    return users.User(**dict(row)) if row else None


def delete(token: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash(token),))
