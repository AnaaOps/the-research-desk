"""Password authentication, revocable database sessions, and CSRF protection."""
import hashlib
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
import sqlite3
from typing import Optional

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status

from . import database
from .config import settings
from .schemas import CsrfResponse, LoginRequest, SignupRequest, UserResponse

router = APIRouter(prefix="/api/auth", tags=["authentication"])
_password_hasher = PasswordHasher()
_dummy_password_hash = _password_hasher.hash(secrets.token_urlsafe(32))
_auth_hits = defaultdict(deque)
_auth_hits_lock = threading.Lock()
CSRF_TTL_SECONDS = 30 * 60


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _user_response(user: dict) -> UserResponse:
    return UserResponse(id=user.get("id", user.get("user_id")), name=user["name"],
                        email=user["email"], created_at=user["created_at"], role=user.get("role", "user"))


def _check_auth_rate(request: Request, action: str, limit: Optional[int] = None) -> None:
    ip = request.client.host if request.client else "unknown"
    key = (action, ip)
    now = time.monotonic()
    with _auth_hits_lock:
        hits = _auth_hits[key]
        while hits and now - hits[0] > 60:
            hits.popleft()
        if len(hits) >= (settings.auth_rate_limit_per_minute if limit is None else limit):
            raise HTTPException(status_code=429, detail="Too many authentication attempts. Try again later.",
                                headers={"Retry-After": "60"})
        hits.append(now)


def _session_for_request(request: Request):
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return None
    session = database.session_by_token_hash(_token_hash(raw_token))
    if session:
        request.state.auth_session_id = session["session_id"]
    return session


def get_current_user(request: Request) -> UserResponse:
    """Resolve a valid opaque session cookie into the authenticated user."""
    session = _session_for_request(request)
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return _user_response(session)


def require_admin(user: UserResponse = Depends(get_current_user)) -> UserResponse:
    """Authorize from SQLite on every request; never trust a client-supplied role."""
    if database.user_role(user.id) != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required.")
    return user


def _validate_csrf(request: Request, session_id: Optional[str]) -> None:
    token = request.headers.get("X-CSRF-Token", "")
    if not token or len(token) > 256 or not database.valid_csrf_token(_token_hash(token), session_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing or invalid.")


def require_csrf(request: Request) -> None:
    """Validate a CSRF token for unauthenticated signup/login requests."""
    session = _session_for_request(request)
    _validate_csrf(request, session["session_id"] if session else None)


def require_authenticated_csrf(
    request: Request,
    user: UserResponse = Depends(get_current_user),
) -> UserResponse:
    _validate_csrf(request, request.state.auth_session_id)
    return user


def _issue_session(user: dict, request: Request, response: Response) -> None:
    old_token = request.cookies.get(settings.session_cookie_name)
    if old_token:
        database.delete_session_by_token_hash(_token_hash(old_token))

    now = _now()
    expires_at = now + timedelta(seconds=settings.session_ttl_seconds)
    raw_token = secrets.token_urlsafe(32)
    database.create_session(uuid.uuid4().hex, user["id"], _token_hash(raw_token),
                            _timestamp(now), _timestamp(expires_at))
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        max_age=settings.session_ttl_seconds,
        expires=expires_at,
        httponly=True,
        secure=settings.environment.casefold() == "production" or request.url.scheme == "https",
        samesite="lax",
        path="/",
    )


@router.get("/csrf", response_model=CsrfResponse)
def get_csrf_token(request: Request, response: Response) -> CsrfResponse:
    _check_auth_rate(request, "csrf", limit=60)
    response.headers["Cache-Control"] = "no-store"
    session = _session_for_request(request)
    token = secrets.token_urlsafe(32)
    now = _now()
    database.create_csrf_token(_token_hash(token), session["session_id"] if session else None,
                               _timestamp(now), _timestamp(now + timedelta(seconds=CSRF_TTL_SECONDS)))
    return CsrfResponse(csrf_token=token)


@router.post("/signup", response_model=UserResponse, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(require_csrf)])
def signup(payload: SignupRequest, request: Request, response: Response) -> UserResponse:
    _check_auth_rate(request, "signup")
    if database.user_by_email(payload.email):
        raise HTTPException(status_code=409, detail="An account with this email already exists.")

    user = {"id": uuid.uuid4().hex, "name": payload.name, "email": payload.email,
            "password_hash": _password_hasher.hash(payload.password), "created_at": _timestamp(_now())}
    try:
        database.create_user(user["id"], user["name"], user["email"], user["password_hash"], user["created_at"])
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    _issue_session(user, request, response)
    return _user_response(user)


@router.post("/login", response_model=UserResponse, dependencies=[Depends(require_csrf)])
def login(payload: LoginRequest, request: Request, response: Response) -> UserResponse:
    _check_auth_rate(request, "login")
    user = database.user_by_email(payload.email)
    password_hash = user["password_hash"] if user else _dummy_password_hash
    try:
        valid_password = _password_hasher.verify(password_hash, payload.password)
    except (VerifyMismatchError, VerificationError):
        valid_password = False
    if not user or not valid_password:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    _issue_session(user, request, response)
    return _user_response(user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    user: UserResponse = Depends(require_authenticated_csrf),
) -> Response:
    del user
    raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        database.delete_session_by_token_hash(_token_hash(raw_token))
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(key=settings.session_cookie_name, path="/", httponly=True,
                           secure=settings.environment.casefold() == "production" or request.url.scheme == "https",
                           samesite="lax")
    return response


@router.get("/me", response_model=UserResponse)
def me(response: Response, user: UserResponse = Depends(get_current_user)) -> UserResponse:
    response.headers["Cache-Control"] = "no-store"
    return user


def socket_user(ws) -> Optional[UserResponse]:
    """Resolve the session cookie on a WebSocket handshake (read-only streams need no CSRF token)."""
    raw_token = ws.cookies.get(settings.session_cookie_name)
    session = database.session_by_token_hash(_token_hash(raw_token)) if raw_token else None
    return _user_response(session) if session else None
