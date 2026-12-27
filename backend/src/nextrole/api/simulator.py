"""Developer failure simulator of the web app (the Streamlit sidebar box), only with NEXTROLE_DEV=1.

The browser sends the chosen failure as headers. Without dev mode the headers are ignored and
GET /simulator does not exist, whatever the browser sends.
"""
from typing import Annotated, get_args

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from nextrole import config, resilience

KIND_HEADER = "X-NextRole-Failure"
TOOL_HEADER = "X-NextRole-Failure-Tool"
TOOL_KINDS = ("tool_unavailable", "timeout")  # these need a tool

router = APIRouter(tags=["developer"])


class Simulator(BaseModel):
    kinds: list[str]
    tool_kinds: list[str]
    tools: list[str]
    timeout_s: int
    fallback_model: str


async def apply_simulation(
    kind: Annotated[str | None, Header(alias=KIND_HEADER)] = None,
    tool: Annotated[str | None, Header(alias=TOOL_HEADER)] = None,
) -> None:
    """App-wide dependency: simulated failure for this request and its threads.

    async, because context variables set in a sync dependency do not reach the endpoint.
    """
    if not config.DEV_MODE or not kind:
        return
    if kind not in get_args(resilience.SimulationKind):
        raise HTTPException(400, "Unknown failure.")
    if kind in TOOL_KINDS and tool not in resilience.SIMULATABLE_TOOLS:
        raise HTTPException(400, "Unknown tool.")
    resilience.set_simulation(kind, tool if kind in TOOL_KINDS else None)


@router.get("/simulator")
def options() -> Simulator:
    if not config.DEV_MODE:
        raise HTTPException(404, "Not Found")
    return Simulator(
        kinds=list(resilience.SIMULATION_KINDS),
        tool_kinds=list(TOOL_KINDS),
        tools=resilience.SIMULATABLE_TOOLS,
        timeout_s=config.TOOL_TIMEOUT_S,
        fallback_model=config.FALLBACK_MODEL,
    )
