"""Login with a server-side session: the browser only holds a random token in an HttpOnly cookie."""
import threading
import time
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from pydantic import BaseModel

from nextrole import config, sessions, users
from nextrole.limits import WINDOW_SECONDS, check_rate_limit
from nextrole.monitoring import log_event

# Login and register attempts per client IP (in memory: per process, reset on restart)
_attempts: dict[str, list[float]] = {}
_lock = threading.Lock()  # sync endpoints run in parallel threads


class _HideInputRoute(APIRoute):
    """FastAPI's default 422 response repeats the request body, which would return the password."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def handle(request: Request) -> Response:
            try:
                return await handler(request)
            except RequestValidationError as e:
                errors = [{key: error[key] for key in ("loc", "msg", "type")} for error in e.errors()]
                return JSONResponse({"detail": errors}, status_code=422)

        return handle


router = APIRouter(prefix="/auth", tags=["auth"], route_class=_HideInputRoute)

SessionToken = Annotated[str | None, Cookie(alias=config.SESSION_COOKIE)]


class Credentials(BaseModel):
    username: str
    password: str


def limit_attempts(request: Request) -> None:
    """429 if this IP made too many login / register attempts in the last minute."""
    ip = request.client.host if request.client else "unknown"
    now = time.time()
    with _lock:
        # Forget IPs without a recent attempt, so the dict does not grow forever
        for old in [key for key, times in _attempts.items() if now - times[-1] >= WINDOW_SECONDS]:
            del _attempts[old]
        recent = [t for t in _attempts.get(ip, []) if now - t < WINDOW_SECONDS]
        ok, wait = check_rate_limit(recent, now)
        if ok:
            _attempts[ip] = recent + [now]
    if not ok:
        log_event("rate_limit", step="auth", reason="auth")
        raise HTTPException(
            429, f"Too many attempts. Please wait {wait:.0f} s.", headers={"Retry-After": f"{wait:.0f}"}
        )


def get_current_user(token: SessionToken = None) -> sessions.SessionUser:
    """Dependency for protected endpoints: the logged-in user, or 401."""
    user = sessions.get_user(token) if token else None
    if user is None:
        raise HTTPException(401, "Not logged in.")
    return user


def get_optional_user(token: SessionToken = None) -> sessions.SessionUser | None:
    """Dependency for public endpoints that show less without a login."""
    return sessions.get_user(token) if token else None


def _cookie_options() -> dict:
    return {"path": "/", "httponly": True, "samesite": "lax", "secure": config.COOKIE_SECURE}


def _start_session(response: Response, user: users.User, old_token: str | None) -> users.User:
    if old_token:
        sessions.delete(old_token)  # the new cookie replaces it
    response.set_cookie(
        config.SESSION_COOKIE,
        sessions.create(user.id),
        max_age=config.SESSION_DAYS * 24 * 3600,
        **_cookie_options(),
    )
    return user


@router.post("/register", dependencies=[Depends(limit_attempts)])
def register(credentials: Credentials, response: Response, token: SessionToken = None) -> users.User:
    try:
        user = users.register(credentials.username, credentials.password)
    except users.RegistrationClosed as e:
        raise HTTPException(403, str(e)) from None
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    return _start_session(response, user, token)


@router.post("/login", dependencies=[Depends(limit_attempts)])
def login(credentials: Credentials, response: Response, token: SessionToken = None) -> users.User:
    try:
        user = users.login(credentials.username, credentials.password)
    except ValueError:  # bcrypt rejects passwords over 72 bytes
        user = None
    if user is None:
        raise HTTPException(401, users.LOGIN_FAILED)
    return _start_session(response, user, token)


@router.post("/logout", status_code=204)
def logout(response: Response, token: SessionToken = None) -> None:
    if token:
        sessions.delete(token)
    response.delete_cookie(config.SESSION_COOKIE, **_cookie_options())


@router.get("/me")
def me(user: Annotated[users.User, Depends(get_current_user)]) -> users.User:
    return user
