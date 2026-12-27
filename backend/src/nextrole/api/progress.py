"""Live progress of a long request as Server-Sent Events (what Streamlit shows with st.status / st.progress).

A client that sends "Accept: text/event-stream" gets these events, any other client the plain JSON result:
  step      {"id", "name", "state": "running" | "done" | "failed", "seconds", "saved"}
  progress  {"fraction": 0-1, "text"}
  result    the same JSON as without streaming (last event)
  error     {"status", "detail"}, instead of the result (last event)

Login, input checks and limits run before the stream starts, so they stay normal HTTP errors.
Events carry step names only, never arguments, results or error reasons.
"""
import asyncio
import contextvars
import json
import queue
import threading
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi import HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from nextrole.monitoring import log_event, logger
from nextrole.resilience import safe_traceback

MEDIA_TYPE = "text/event-stream"
SERVER_ERROR = "Something went wrong on the server. Please try again."
POLL_S = 0.05

Emit = Callable[[str, dict[str, Any]], None]  # (event name, data)


def wants_stream(request: Request) -> bool:
    return MEDIA_TYPE in request.headers.get("accept", "")


def step(
    emit: Emit | None,
    name: str,
    state: str,
    seconds: float | None = None,
    saved: bool = False,
    step_id: str | None = None,
) -> None:
    """One step event; without emit (no streaming) nothing happens. step_id: if a name can occur twice."""
    if emit:
        emit("step", {"id": step_id or name, "name": name, "state": state, "seconds": seconds, "saved": saved})


def stream(work: Callable[[Emit], BaseModel]) -> StreamingResponse:
    """Run work(emit) in its own thread and send its events while it runs.

    The thread gets a copy of the request's context (model, API key, user). It finishes even if the
    client disconnects, as a request without streaming does: the answer is saved and the cost counted.
    """
    events: queue.SimpleQueue[tuple[str, Any]] = queue.SimpleQueue()

    def emit(event: str, data: dict[str, Any]) -> None:
        events.put((event, data))

    def run() -> None:
        try:
            emit("result", work(emit).model_dump(mode="json"))
        except HTTPException as e:  # the masked errors of the endpoint
            emit("error", {"status": e.status_code, "detail": e.detail})
        except Exception as e:  # noqa: BLE001 - logged without messages, generic answer
            logger.error("request failed:\n%s", safe_traceback(e), extra={"step": "progress"})
            log_event("error", step="progress", error=type(e).__name__)
            emit("error", {"status": 500, "detail": SERVER_ERROR})

    threading.Thread(target=contextvars.copy_context().run, args=(run,), name="progress").start()

    async def body() -> AsyncIterator[str]:
        while True:
            try:
                event, data = events.get_nowait()
            except queue.Empty:
                await asyncio.sleep(POLL_S)  # waiting must not occupy a thread of the pool
                continue
            yield f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"
            if event in ("result", "error"):
                return

    # Proxies must not collect the events before sending them
    headers = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    return StreamingResponse(body(), media_type=MEDIA_TYPE, headers=headers)
