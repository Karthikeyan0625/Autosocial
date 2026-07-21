# ═══════════════════════════════════════════════════════════════
# backend/dependencies.py — FastAPI Depends() callables
# ═══════════════════════════════════════════════════════════════
# This module owns the ONE canonical get_db() for the whole project.
# database.py deliberately does NOT define get_db() anymore.
# All routers must import get_db from here, including auth.py.
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Dict, Generator, Optional, Tuple

from fastapi import Depends, Header, HTTPException, Query, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import SessionLocal
from backend.models import User
from backend.security import (
    TokenVerificationError,
    constant_time_compare,
    decode_token,
    extract_user_id,
    is_token_revoked,
)


# ─── DATABASE SESSION ─────────────────────────────────────────
def get_db() -> Generator[Session, None, None]:
    """
    Yields a DB session with automatic commit on success and
    rollback on exception.  This is the ONLY get_db() in the project.
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


# ─── BEARER TOKEN EXTRACTION ──────────────────────────────────
_bearer_scheme = HTTPBearer(auto_error=False)


def _get_raw_token(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header. Use: Bearer <token>",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


# ─── CURRENT USER ─────────────────────────────────────────────
def get_current_user(
    token: str = Depends(_get_raw_token),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_token(token, expected_type="access")
    except TokenVerificationError:
        raise credentials_exception

    jti: Optional[str] = payload.get("jti")
    if jti and is_token_revoked(jti):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has been revoked. Please log in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = extract_user_id(payload)
    except TokenVerificationError:
        raise credentials_exception

    user: Optional[User] = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception

    return user


def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    if not current_user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is deactivated. Please contact support.",
        )
    return current_user


def get_current_verified_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    if not current_user.is_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Please verify your email address before proceeding.",
        )
    return current_user


def get_current_admin_user(
    current_user: User = Depends(get_current_active_user),
) -> User:
    if not getattr(current_user, "is_admin", False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required.",
        )
    return current_user


# ─── REFRESH TOKEN ────────────────────────────────────────────
def get_refresh_token_payload(
    token: str = Depends(_get_raw_token),
) -> dict:
    try:
        return decode_token(token, expected_type="refresh")
    except TokenVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        )


# ─── PAGINATION ───────────────────────────────────────────────
class PaginationParams:
    def __init__(
        self,
        page:      int = Query(1,  ge=1,        description="Page number (1-based)"),
        page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    ):
        self.page      = page
        self.page_size = page_size
        self.offset    = (page - 1) * page_size


def get_pagination(params: PaginationParams = Depends()) -> PaginationParams:
    return params


# ─── RATE LIMITING ────────────────────────────────────────────
@dataclass
class _RateLimiter:
    max_requests:    int
    window_seconds:  int
    _lock:   threading.Lock               = field(default_factory=threading.Lock, init=False, repr=False)
    _buckets: Dict[str, Tuple[int, float]] = field(
        default_factory=lambda: defaultdict(lambda: (0, time.monotonic())),
        init=False,
        repr=False,
    )

    def is_allowed(self, key: str) -> bool:
        with self._lock:
            count, window_start = self._buckets[key]
            now = time.monotonic()
            if now - window_start >= self.window_seconds:
                self._buckets[key] = (1, now)
                return True
            if count < self.max_requests:
                self._buckets[key] = (count + 1, window_start)
                return True
            return False


_auth_limiter   = _RateLimiter(max_requests=10,  window_seconds=60)
_upload_limiter = _RateLimiter(max_requests=30,  window_seconds=60)
_api_limiter    = _RateLimiter(max_requests=200, window_seconds=60)


def _client_ip(request: Request) -> str:
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit_auth(request: Request) -> None:
    if not _auth_limiter.is_allowed(_client_ip(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please wait 60 seconds.",
            headers={"Retry-After": "60"},
        )


def rate_limit_upload(request: Request) -> None:
    if not _upload_limiter.is_allowed(_client_ip(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Upload rate limit exceeded. Please slow down.",
            headers={"Retry-After": "60"},
        )


def rate_limit_api(request: Request) -> None:
    if not _api_limiter.is_allowed(_client_ip(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="API rate limit exceeded.",
            headers={"Retry-After": "60"},
        )


# ─── INTERNAL API KEY ─────────────────────────────────────────
def verify_internal_api_key(x_api_key: str = Header(...)) -> None:
    if not constant_time_compare(x_api_key, settings.INTERNAL_API_KEY):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid internal API key.",
        )


# ─── SETTINGS SINGLETON ───────────────────────────────────────
@lru_cache(maxsize=1)
def get_settings():
    return settings