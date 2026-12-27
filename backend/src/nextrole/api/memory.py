"""'My memory' of the logged-in user: see, add or edit, delete one item, delete everything.

The user id always comes from the session, never from the request.
"""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path
from pydantic import BaseModel

from nextrole import chat_history, learning_plans, users
from nextrole.api.limits import CurrentUser

router = APIRouter(prefix="/memory", tags=["memory"])

SOURCE = "memory page"  # as in Streamlit
BUSY = "An answer or learning plan is still being created. Please wait and try again."
MAX_ID = 2**63 - 1  # larger numbers do not fit into SQLite


class MemoryList(BaseModel):
    items: list[users.Memory]


class MemoryValue(BaseModel):
    value: str


class DeletedAll(MemoryList):
    deleted: int  # number of memory items


def _list(user_id: int) -> MemoryList:
    return MemoryList(items=users.list_memories(user_id))


@router.get("")
def list_memory(user: CurrentUser) -> MemoryList:
    return _list(user.id)


@router.put("/{key}")
def save_memory(key: str, body: MemoryValue, user: CurrentUser) -> MemoryList:
    """Add or replace the value of a key; key and value are checked as in Streamlit."""
    try:
        users.upsert_memory(user.id, key, body.value, source=SOURCE)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return _list(user.id)


@router.delete("/{memory_id}")
def delete_memory(memory_id: Annotated[int, Path(ge=1, le=MAX_ID)], user: CurrentUser) -> MemoryList:
    # Same answer for unknown items and items of other users
    if not users.delete_memory(user.id, memory_id):
        raise HTTPException(404, "This item does not exist any more.")
    return _list(user.id)


@router.delete("")
def delete_all_memory(user: CurrentUser) -> DeletedAll:
    """Also removes skills, learning plan and chat (users.delete_all).

    Refused while a chat answer or plan is being created, which would save deleted data again.
    """
    held = []
    try:
        for lock in (chat_history.user_lock(user.id), learning_plans.user_lock(user.id)):
            if not lock.acquire(blocking=False):
                raise HTTPException(409, BUSY)
            held.append(lock)
        count = users.delete_all(user.id)
    finally:
        for lock in held:
            lock.release()
    return DeletedAll(items=[], deleted=count)
