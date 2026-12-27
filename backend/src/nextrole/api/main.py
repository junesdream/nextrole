"""FastAPI backend (replaces the Streamlit app step by step).

Run from backend/: uv run uvicorn nextrole.api.main:app --reload
"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from nextrole.api import (
    ai_choice,
    analytics,
    auth,
    chat,
    knowledge,
    learning_plan,
    limits,
    live_updates,
    memory,
    plan_steps,
    profile,
    simulator,
    skill_gap,
)
from nextrole.monitoring import setup_logging

FRONTEND_ORIGIN = "http://localhost:3000"  # Next.js dev server


@asynccontextmanager
async def lifespan(_: FastAPI):
    setup_logging()  # logs/nextrole.log and console, as in Streamlit
    yield


# The failure simulator applies to every endpoint; it does nothing without NEXTROLE_DEV=1
app = FastAPI(title="NextRole API", lifespan=lifespan, dependencies=[Depends(simulator.apply_simulation)])
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=True,  # the browser sends the session cookie
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(ai_choice.router)
app.include_router(limits.router)
app.include_router(profile.router)
app.include_router(skill_gap.router)
app.include_router(learning_plan.router)
app.include_router(plan_steps.router)
app.include_router(chat.router)
app.include_router(memory.router)
app.include_router(knowledge.router)
app.include_router(live_updates.router)
app.include_router(analytics.router)
app.include_router(simulator.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
