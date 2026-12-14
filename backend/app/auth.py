"""Accounts: password hashing (PBKDF2, standard library) and cookie sessions.

The browser holds a random token in an HttpOnly cookie. The database stores only a SHA-256 hash of it,
so a copy of the database cannot be used to log in.
"""
import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, Request, WebSocket

from . import database
from .config import settings
from .schemas import User

COOKIE = "rd_session"
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")
_DUMMY = None


def hash_password(password: str, salt: Optional[bytes] = None, iterations: Optional[int] = None) -> str:
    salt = salt or secrets.token_bytes(16)
    n = iterations or settings.password_iterations
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, n)
    return f"pbkdf2_sha256${n}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, n, salt, digest = stored.split("$")
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(n))
        return hmac.compare_digest(candidate.hex(), digest)
    except (ValueError, TypeError):
        return False


def check_signup(email: str, password: str, name: str) -> tuple:
    """Returns cleaned (email, name) or raises 422 with a message the form can show."""
    email, name = (email or "").strip().lower(), " ".join((name or "").split())
    if not name:
        raise HTTPException(422, "Please enter your name.")
    if not _EMAIL.match(email) or len(email) > 254:
        raise HTTPException(422, "Please enter a valid email address.")
    if len(password) < 8:
        raise HTTPException(422, "Password must be at least 8 characters.")
    if not password.strip():
        raise HTTPException(422, "Password cannot be only spaces.")
    return email, name


def burn_time(password: str) -> None:
    """Login for an unknown email still costs one hash, so response time does not reveal which emails exist."""
    global _DUMMY
    _DUMMY = _DUMMY or hash_password("placeholder")
    verify_password(password, _DUMMY)


def new_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + timedelta(days=settings.session_days)
    database.create_session(_digest(token), user_id, expires.isoformat())
    return token


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def user_for_token(token: Optional[str]) -> Optional[User]:
    if not token:
        return None
    return database.session_user(_digest(token), datetime.now(timezone.utc).isoformat())


def end_session(token: Optional[str]) -> None:
    if token:
        database.delete_session(_digest(token))


def current_user(request: Request) -> User:
    user = user_for_token(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(401, "Please log in to continue.")
    return user


def socket_user(ws: WebSocket) -> Optional[User]:
    return user_for_token(ws.cookies.get(COOKIE))
