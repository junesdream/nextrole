"""Chat history of a web user (table chat_messages, schema in users.py).

Every query filters by user_id, so one user can never read or change another user's messages.
"""
import json
import threading
from contextlib import closing
from typing import Any, Literal

from pydantic import BaseModel

from nextrole import users
from nextrole.integrations.github_issues import GitHubIssue

_locks_guard = threading.Lock()
_user_locks: dict[int, threading.Lock] = {}


class ToolCall(BaseModel):
    name: str
    args: dict[str, Any]
    result: Any = None
    summary: str
    display: Literal["json", "error", "text"]


class Source(BaseModel):
    ad_id: int | None
    source: str
    url: str | None
    title: str | None
    esco_label: str | None
    score: float
    score_label: str
    snippet: str
    shortened: bool
    text: str


class IssueProposal(BaseModel):
    id: str
    key: str
    skill: str
    title: str
    body: str
    issue: GitHubIssue | None = None
    cancelled: bool = False


class AnswerUsage(BaseModel):
    input_tokens: int
    output_tokens: int
    cost: float


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    # Assistant messages only
    tool_calls: list[ToolCall] = []
    sources: list[Source] = []
    usage: AnswerUsage | None = None
    preferences: dict[str, str] = {}
    fallback_models: list[str] = []  # labels
    issue_proposals: list[IssueProposal] = []
    saved_preferences: list[str] = []  # keys saved by remember_preference


def user_lock(user_id: int) -> threading.Lock:
    """Held while an answer is written or the chat is cleared."""
    with _locks_guard:
        return _user_locks.setdefault(user_id, threading.Lock())


def _rows(user_id: int) -> list[tuple[int, Message]]:
    with closing(users._connect()) as conn:
        rows = conn.execute(
            "SELECT id, message FROM chat_messages WHERE user_id = ? ORDER BY id", (user_id,)
        ).fetchall()
    return [(row["id"], Message.model_validate_json(row["message"])) for row in rows]


def load(user_id: int) -> list[Message]:
    return [message for _, message in _rows(user_id)]


def append(user_id: int, messages: list[Message]) -> None:
    with closing(users._connect()) as conn, conn:
        conn.executemany(
            "INSERT INTO chat_messages (user_id, message) VALUES (?, ?)",
            [(user_id, message.model_dump_json()) for message in messages],
        )


def clear(user_id: int) -> None:
    with closing(users._connect()) as conn, conn:
        conn.execute("DELETE FROM chat_messages WHERE user_id = ?", (user_id,))


def find_proposal(user_id: int, proposal_id: str) -> IssueProposal | None:
    """An issue draft in this user's history."""
    for _, message in _rows(user_id):
        for proposal in message.issue_proposals:
            if proposal.id == proposal_id:
                return proposal
    return None


def update_proposal(user_id: int, proposal_id: str, **changes: Any) -> None:
    for row_id, message in _rows(user_id):
        for i, proposal in enumerate(message.issue_proposals):
            if proposal.id != proposal_id:
                continue
            message.issue_proposals[i] = proposal.model_copy(update=changes)
            data = json.dumps(message.model_dump(mode="json"), ensure_ascii=False)
            with closing(users._connect()) as conn, conn:
                conn.execute(
                    "UPDATE chat_messages SET message = ? WHERE id = ? AND user_id = ?", (data, row_id, user_id)
                )
            return
