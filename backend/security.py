# ═══════════════════════════════════════════════════════════════
# backend/security.py — JWT, password hashing, token revocation
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

import secrets
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple

import bcrypt
from jose import JWTError, jwt

from backend.config import settings

# ─── PASSWORD HASHING ─────────────────────────────────────────

def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain[:72].encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain[:72].encode("utf-8"), hashed.encode("utf-8"))


def generate_temp_password(length: int = 16) -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!@#$%"
    return "".join(secrets.choice(alphabet) for _ in range(length))


# ─── TOKEN CONSTANTS ──────────────────────────────────────────
ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE  = "access"
REFRESH_TOKEN_TYPE = "refresh"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# ─── TOKEN CREATION ───────────────────────────────────────────
def create_access_token(
    user_id: int,
    extra_claims: Optional[dict] = None,
) -> Tuple[str, int]:
    """Returns (token_string, expires_in_seconds)."""
    expire_seconds: int = settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    now    = _utc_now()
    expire = now + timedelta(seconds=expire_seconds)
    jti    = str(uuid.uuid4())

    payload: dict = {
        "sub":  str(user_id),
        "iat":  int(now.timestamp()),
        "exp":  int(expire.timestamp()),
        "jti":  jti,
        "type": ACCESS_TOKEN_TYPE,
    }
    if extra_claims:
        payload.update(extra_claims)

    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)
    return token, expire_seconds


def create_refresh_token(user_id: int) -> Tuple[str, int]:
    """Returns (token_string, expires_in_seconds)."""
    expire_seconds: int = settings.REFRESH_TOKEN_EXPIRE_DAYS * 86_400
    now    = _utc_now()
    expire = now + timedelta(seconds=expire_seconds)
    jti    = str(uuid.uuid4())

    payload: dict = {
        "sub":  str(user_id),
        "iat":  int(now.timestamp()),
        "exp":  int(expire.timestamp()),
        "jti":  jti,
        "type": REFRESH_TOKEN_TYPE,
    }

    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=ALGORITHM)
    return token, expire_seconds


# ─── TOKEN VERIFICATION ───────────────────────────────────────
class TokenVerificationError(Exception):
    """Raised when a JWT cannot be verified."""


def decode_token(token: str, expected_type: str = ACCESS_TOKEN_TYPE) -> dict:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError as exc:
        raise TokenVerificationError(f"JWT decode error: {exc}") from exc

    token_type = payload.get("type")
    if token_type != expected_type:
        raise TokenVerificationError(
            f"Token type mismatch: expected '{expected_type}', got '{token_type}'."
        )

    sub = payload.get("sub")
    if sub is None:
        raise TokenVerificationError("Token is missing 'sub' claim.")

    return payload


def extract_user_id(payload: dict) -> int:
    try:
        return int(payload["sub"])
    except (KeyError, ValueError, TypeError) as exc:
        raise TokenVerificationError("Invalid 'sub' claim in token.") from exc


# ─── JTI REVOCATION STORE ─────────────────────────────────────
@dataclass
class _RevocationStore:
    _lock:  threading.Lock       = field(default_factory=threading.Lock, init=False, repr=False)
    _store: Dict[str, float]     = field(default_factory=dict,           init=False, repr=False)

    def revoke(self, jti: str, exp_timestamp: float) -> None:
        with self._lock:
            self._store[jti] = exp_timestamp

    def is_revoked(self, jti: str) -> bool:
        with self._lock:
            return jti in self._store

    def purge_expired(self) -> int:
        now = _utc_now().timestamp()
        with self._lock:
            expired = [jti for jti, exp in self._store.items() if exp < now]
            for jti in expired:
                del self._store[jti]
        return len(expired)


_revocation_store = _RevocationStore()


def revoke_token(jti: str, exp_timestamp: float) -> None:
    _revocation_store.revoke(jti, exp_timestamp)


def is_token_revoked(jti: str) -> bool:
    return _revocation_store.is_revoked(jti)


# ─── API KEY UTILITIES ────────────────────────────────────────
def generate_api_key(prefix: str = "ask") -> str:
    return f"{prefix}_{secrets.token_hex(16)}"


def constant_time_compare(val1: str, val2: str) -> bool:
    return secrets.compare_digest(val1.encode(), val2.encode())


# ─── MISC TOKENS ──────────────────────────────────────────────
def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def generate_password_reset_token() -> str:
    return secrets.token_urlsafe(48)


def generate_email_verification_token() -> str:
    return secrets.token_urlsafe(32)