import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.errors import AppError
from app.models import AuthSession, Classroom, User, now

COOKIE = "guru_session"
_N, _R, _P = 2**15, 8, 1


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"scrypt${salt.hex()}${_scrypt(password, salt).hex()}"


def verify_password(password: str, stored: str) -> bool:
    if stored.count("$") != 2:
        return False  # guests have no password to sign in with
    _, salt, digest = stored.split("$")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), bytes.fromhex(digest))


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, maxmem=64 * 1024 * 1024)


# Compared against when the email is unknown, so that response time does not reveal who has an account.
DUMMY_HASH = hash_password(secrets.token_hex(8))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User, response: Response) -> None:
    settings = get_settings()
    token = secrets.token_urlsafe(32)
    lifetime = timedelta(days=settings.session_days)
    db.add(AuthSession(token_hash=_token_hash(token), user_id=user.id, expires_at=now() + lifetime))
    db.commit()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def end_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        session = db.get(AuthSession, _token_hash(token))
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(COOKIE, path="/", secure=get_settings().cookie_secure, httponly=True, samesite="lax")


def optional_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User | None:
    token = request.cookies.get(COOKIE)
    session = db.get(AuthSession, _token_hash(token)) if token else None
    if session is None or session.expires_at < now():
        return None
    return session.user


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise AppError(401, "signed_out", "Please sign in to continue.")
    return user


def current_student(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "student":
        raise AppError(403, "students_only", "This is only available to student accounts.")
    return user


def current_teacher(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "teacher":
        raise AppError(403, "teachers_only", "This is only available to teacher accounts.")
    return user


class RateLimiter:
    """Sliding window, kept in memory. Run behind a shared limiter if the API is ever scaled past one process."""

    def __init__(self, limit: int, seconds: float) -> None:
        self.limit = limit
        self.seconds = seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        moment = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= moment - self.seconds:
                hits.popleft()
            if len(hits) >= self.limit:
                wait = int(hits[0] + self.seconds - moment) + 1
                raise AppError(429, "slow_down", "Too many requests. Please wait a moment.", retry_after=wait)
            hits.append(moment)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


sign_in_limit = RateLimiter(limit=10, seconds=300)
guest_limit = RateLimiter(limit=60, seconds=300)
"""Looser than signing in: a whole panel of judges may share one address."""
ai_limit = RateLimiter(limit=40, seconds=600)

# No 0/O or 1/I: codes get read off a board and typed on phones.
_CODE_LETTERS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def new_join_code(db: Session) -> str:
    while True:
        code = "".join(secrets.choice(_CODE_LETTERS) for _ in range(6))
        if db.scalar(select(Classroom).where(Classroom.join_code == code)) is None:
            return code
