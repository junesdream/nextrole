"""User accounts and per-user memory (SQLite at config.USERS_DB, created on first use).

Privacy: passwords are stored only as bcrypt hashes; passwords, hashes and memory values are never logged.
Every memory query filters by user_id, so one user can never read or change another user's items.
"""
import logging
import re
import sqlite3
from collections.abc import MutableMapping
from contextlib import closing
from datetime import datetime

import bcrypt
from pydantic import BaseModel

from nextrole import config
from nextrole.guard import check_user_input

logger = logging.getLogger("nextrole")

LOGIN_FAILED = "Invalid username or password."  # same message whether the user exists or not
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

# Keys the chat tool remember_preference may write; "cv" only comes from the profile page (opt-in)
PREFERENCE_KEYS = ("language", "answer_length", "target_role", "note")
MEMORY_KEYS = (*PREFERENCE_KEYS, "cv")

# Hash for unknown users, so a failed login takes as long as a wrong password
_DUMMY_HASH = bcrypt.hashpw(b"not-a-real-password", bcrypt.gensalt())

_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    source TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (user_id, key)
);
CREATE TABLE IF NOT EXISTS session_roles (
    session_id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    target_role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profile_skills (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    skills TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS learning_plans (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    record TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    message TEXT NOT NULL
);
"""


class User(BaseModel):
    id: int
    username: str


class Memory(BaseModel):
    id: int
    key: str
    value: str
    source: str  # where it came from: "chat", "profile", "memory page"
    created_at: str
    updated_at: str


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    """New connection (Streamlit runs pages in threads); creates the file and tables on first use."""
    config.USERS_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.USERS_DB)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(_SCHEMA)
    return conn


# --- Accounts ---

def _validate_credentials(username: str, password: str) -> None:
    if not config.USERNAME_MIN <= len(username) <= config.USERNAME_MAX:
        raise ValueError(f"Username must have {config.USERNAME_MIN}-{config.USERNAME_MAX} characters.")
    if not USERNAME_RE.match(username):
        raise ValueError("Username may only contain letters, digits, '.', '_' and '-'.")
    if len(password) < config.PASSWORD_MIN:
        raise ValueError(f"Password must have at least {config.PASSWORD_MIN} characters.")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password is too long (max 72 bytes).")


class RegistrationClosed(ValueError):
    """config.REGISTRATION_CLOSED is on."""


def register(username: str, password: str) -> User:
    """Create an account. Raises ValueError with a message for the UI."""
    if config.REGISTRATION_CLOSED:
        raise RegistrationClosed("Registration is closed on this server.")
    username = username.strip()
    _validate_credentials(username, password)
    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("ascii")
    try:
        with closing(_connect()) as conn, conn:
            cursor = conn.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (username, password_hash, _now()),
            )
    except sqlite3.IntegrityError:
        raise ValueError("This username is already taken.") from None
    logger.info("user registered: user_id=%d", cursor.lastrowid, extra={"step": "auth"})
    return User(id=cursor.lastrowid, username=username)


def login(username: str, password: str) -> User | None:
    """The user if username and password match, else None (show LOGIN_FAILED)."""
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT id, username, password_hash FROM users WHERE username = ?", (username.strip(),)
        ).fetchone()
    stored = row["password_hash"].encode("ascii") if row else _DUMMY_HASH
    ok = bcrypt.checkpw(password.encode("utf-8"), stored) and row is not None
    logger.info("login %s", f"ok: user_id={row['id']}" if ok else "failed", extra={"step": "auth"})
    return User(id=row["id"], username=row["username"]) if ok else None


# --- Memory ---

def validate_memory(key: str, value: str) -> str:
    """Cleaned value for a memory key. Raises ValueError for unknown keys or invalid values."""
    if key not in MEMORY_KEYS:
        raise ValueError(f"Unknown key {key!r}. Allowed: {', '.join(MEMORY_KEYS)}.")
    value = (value or "").strip()
    if not value:
        raise ValueError("The value must not be empty.")
    if key == "cv":
        if len(value) > config.MAX_CV_CHARS:
            raise ValueError(f"The CV is too long (max {config.MAX_CV_CHARS} chars).")
        return value
    limit = config.MAX_NOTE_CHARS if key == "note" else config.MAX_MEMORY_CHARS
    guard = check_user_input(value, max_chars=limit)
    if not guard.ok:
        raise ValueError(guard.reason)
    if key == "language":
        # Code ("de") or name ("Deutsch") -> code
        codes = {c.lower(): c for c in config.SUPPORTED_LANGUAGES}
        codes |= {name.lower(): c for c, name in config.SUPPORTED_LANGUAGES.items()}
        if value.lower() not in codes:
            raise ValueError(f"Unsupported language. Allowed: {', '.join(config.SUPPORTED_LANGUAGES.values())}.")
        return codes[value.lower()]
    if key == "answer_length":
        if value.lower() not in config.ANSWER_LENGTHS:
            raise ValueError(f"answer_length must be one of: {', '.join(config.ANSWER_LENGTHS)}.")
        return value.lower()
    return value


def list_memories(user_id: int) -> list[Memory]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT id, key, value, source, created_at, updated_at FROM memories WHERE user_id = ? ORDER BY key",
            (user_id,),
        ).fetchall()
    return [Memory(**dict(row)) for row in rows]


def get_memories(user_id: int) -> dict[str, str]:
    """key -> value of all memory items of the user."""
    return {m.key: m.value for m in list_memories(user_id)}


def upsert_memory(user_id: int, key: str, value: str, source: str) -> Memory:
    """Insert or replace the value of a key (one item per key and user)."""
    value = validate_memory(key, value)
    now = _now()
    with closing(_connect()) as conn, conn:
        conn.execute(
            """INSERT INTO memories (user_id, key, value, source, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT (user_id, key) DO UPDATE SET
                   value = excluded.value, source = excluded.source, updated_at = excluded.updated_at""",
            (user_id, key, value, source, now, now),
        )
        row = conn.execute(
            "SELECT id, key, value, source, created_at, updated_at FROM memories WHERE user_id = ? AND key = ?",
            (user_id, key),
        ).fetchone()
    logger.info("memory saved: user_id=%d key=%s source=%s", user_id, key, source, extra={"step": "memory"})
    return Memory(**dict(row))


def delete_memory(user_id: int, memory_id: int) -> bool:
    """True if the item existed and belonged to this user."""
    with closing(_connect()) as conn, conn:
        deleted = conn.execute("DELETE FROM memories WHERE id = ? AND user_id = ?", (memory_id, user_id)).rowcount
    logger.info("memory deleted: user_id=%d count=%d", user_id, deleted, extra={"step": "memory"})
    return deleted == 1


def delete_all(user_id: int) -> int:
    """Delete all memory items of the user (incl. the stored CV); the account stays. Returns the count."""
    with closing(_connect()) as conn, conn:
        deleted = conn.execute("DELETE FROM memories WHERE user_id = ?", (user_id,)).rowcount
        # The skills saved on the web profile page are personal data too (not counted)
        conn.execute("DELETE FROM profile_skills WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM session_roles WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM learning_plans WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM chat_messages WHERE user_id = ?", (user_id,))
    logger.info("all memory deleted: user_id=%d count=%d", user_id, deleted, extra={"step": "memory"})
    return deleted


def remember_preference(user_id: int, key: str, value: str, source: str = "chat") -> Memory:
    """Chat path: only PREFERENCE_KEYS; a new note is appended to the existing notes."""
    if key not in PREFERENCE_KEYS:
        raise ValueError(f"I can only remember: {', '.join(PREFERENCE_KEYS)}.")
    if key == "note":
        old = get_memories(user_id).get("note")
        value = f"{old}; {value.strip()}" if old else value
    return upsert_memory(user_id, key, value, source)


# --- Profile (same session keys as the Profile page) ---

PROFILE_KEYS = {"target_role": "target_role", "cv": "cv_text"}  # memory key -> session key


def load_profile(state: MutableMapping, user_id: int) -> list[str]:
    """Fill a missing target_role / cv_text in the session from the user's memory.

    The CV is only there if the user opted in ("Remember my CV"). Session values are never overwritten.
    Returns the session keys that were loaded.
    """
    if all(state.get(key) for key in PROFILE_KEYS.values()):
        return []
    memories = get_memories(user_id)
    loaded = []
    for memory_key, session_key in PROFILE_KEYS.items():
        if not state.get(session_key) and memories.get(memory_key):
            state[session_key] = memories[memory_key]
            loaded.append(session_key)
    if loaded:
        logger.info("profile loaded: user_id=%d keys=%s", user_id, loaded, extra={"step": "memory"})
    return loaded


def has_stored_cv(user_id: int) -> bool:
    return "cv" in get_memories(user_id)


def save_profile(user_id: int, target_role: str, cv_text: str, remember_role: bool, remember_cv: bool) -> None:
    """Profile page "Save": remember the role if wanted; store the CV only with the opt-in, else delete a stored CV.

    With the opt-in and an empty cv_text a stored CV is kept.
    """
    if remember_role:
        upsert_memory(user_id, "target_role", target_role, source="profile")
    if remember_cv:
        if cv_text.strip():
            upsert_memory(user_id, "cv", cv_text, source="profile")
    else:
        for memory in list_memories(user_id):
            if memory.key == "cv":
                delete_memory(user_id, memory.id)


# --- Session reset (logout / login) ---

# Kept per browser session: usage and budget, rate-limit and login-attempt timestamps, model choice.
# Everything else is user-specific: profile, CV, chat, analysis/plan results and caches, memories,
# widget state (e.g. memory values on 'My memory'), the session API key and the applied language.
SESSION_KEEP = frozenset({"usage", "request_times", "auth_times", "model"})


def reset_session(state: MutableMapping) -> list[str]:
    """Remove all user-specific keys from a session state. Returns the removed keys (for the log)."""
    removed = [key for key in list(state.keys()) if key not in SESSION_KEEP]
    for key in removed:
        del state[key]
    return removed
