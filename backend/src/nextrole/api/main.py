"""FastAPI backend (replaces the Streamlit app step by step).

Run from backend/: uv run uvicorn nextrole.api.main:app --reload
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from nextrole.api import auth, limits, profile

FRONTEND_ORIGIN = "http://localhost:3000"  # Next.js dev server

app = FastAPI(title="NextRole API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_ORIGIN],
    allow_credentials=True,  # the browser sends the session cookie
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(auth.router)
app.include_router(limits.router)
app.include_router(profile.router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
