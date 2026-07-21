# ═══════════════════════════════════════════════════════════════
# backend/routers/social_accounts.py — Social account management
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from backend.config import settings
from backend.database import SessionLocal
from backend.dependencies import get_current_active_user, get_db, rate_limit_api
from backend.models import SocialAccount, User
from backend.schemas import (
    ErrorResponse,
    MessageResponse,
    PlatformEnum,
    SocialAccountCreate,
    SocialAccountResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/social-accounts",
    tags=["Social Accounts"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
    },
)

# ─── OAUTH CONFIG ─────────────────────────────────────────────
# FIX: all client_id / client_secret lambdas now reference settings fields
# that are properly declared in config.py
_OAUTH_CONFIG: Dict[str, Dict[str, Any]] = {
    "instagram": {
        "auth_url":       "https://api.instagram.com/oauth/authorize",
        "token_url":      "https://api.instagram.com/oauth/access_token",
        "long_token_url": "https://graph.instagram.com/access_token",
        "scope":          "user_profile,user_media",
        "client_id":      lambda: settings.INSTAGRAM_CLIENT_ID,
        "client_secret":  lambda: settings.INSTAGRAM_CLIENT_SECRET,
    },
    "facebook": {
        "auth_url":      "https://www.facebook.com/v19.0/dialog/oauth",
        "token_url":     "https://graph.facebook.com/v19.0/oauth/access_token",
        "scope":         "pages_show_list,pages_read_engagement,pages_manage_posts",
        "client_id":     lambda: settings.FACEBOOK_APP_ID,
        "client_secret": lambda: settings.FACEBOOK_APP_SECRET,
    },
    "linkedin": {
        "auth_url":      "https://www.linkedin.com/oauth/v2/authorization",
        "token_url":     "https://www.linkedin.com/oauth/v2/accessToken",
        "scope":         "openid profile email w_member_social",
        "client_id":     lambda: settings.LINKEDIN_CLIENT_ID,
        "client_secret": lambda: settings.LINKEDIN_CLIENT_SECRET,
    },
    "twitter": {
        "auth_url":      "https://twitter.com/i/oauth2/authorize",
        "token_url":     "https://api.twitter.com/2/oauth2/token",
        "scope":         "tweet.read tweet.write users.read offline.access",
        "client_id":     lambda: settings.TWITTER_CLIENT_ID,
        "client_secret": lambda: settings.TWITTER_CLIENT_SECRET,
    },
}

# FIX: OAuth state store now carries an expiry timestamp so stale entries
# can be purged automatically, preventing a memory leak under load.
# Structure: {state: (user_id, expires_at_monotonic)}
_OAUTH_STATE_TTL_SECONDS = 600   # 10 minutes
_oauth_states: Dict[str, tuple[int, float]] = {}


def _store_oauth_state(user_id: int) -> str:
    """Generate a state token, store it with an expiry, and return the token."""
    _purge_expired_oauth_states()
    state = secrets.token_urlsafe(24)
    _oauth_states[state] = (user_id, time.monotonic() + _OAUTH_STATE_TTL_SECONDS)
    return state


def _pop_oauth_state(state: str) -> Optional[int]:
    """Return the user_id for a valid state token and remove it, or None if invalid/expired."""
    _purge_expired_oauth_states()
    entry = _oauth_states.pop(state, None)
    if entry is None:
        return None
    user_id, expires_at = entry
    if time.monotonic() > expires_at:
        return None
    return user_id


def _purge_expired_oauth_states() -> None:
    now = time.monotonic()
    expired = [s for s, (_, exp) in _oauth_states.items() if now > exp]
    for s in expired:
        del _oauth_states[s]


def _redirect_uri(platform: str) -> str:
    return f"{settings.APP_BASE_URL}/api/v1/social-accounts/oauth/callback/{platform}"


# ─── LIST ACCOUNTS ────────────────────────────────────────────
@router.get("/", response_model=List[SocialAccountResponse])
def list_social_accounts(
    platform:     Optional[PlatformEnum] = Query(None),
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
    _rl:          None    = Depends(rate_limit_api),
) -> List[SocialAccountResponse]:
    query = db.query(SocialAccount).filter(SocialAccount.user_id == current_user.id)
    if platform:
        query = query.filter(SocialAccount.platform == platform.value)
    return query.order_by(SocialAccount.created_at.desc()).all()


@router.get("/{account_id}", response_model=SocialAccountResponse)
def get_social_account(
    account_id:   int,
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> SocialAccountResponse:
    return _get_owned_account(account_id, current_user.id, db)


# ─── MANUAL TOKEN CONNECT ─────────────────────────────────────
@router.post("/connect", response_model=SocialAccountResponse, status_code=201)
def connect_account_manual(
    payload:          SocialAccountCreate,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
    current_user:     User    = Depends(get_current_active_user),
    _rl:              None    = Depends(rate_limit_api),
) -> SocialAccountResponse:
    existing = (
        db.query(SocialAccount)
        .filter(
            SocialAccount.user_id      == current_user.id,
            SocialAccount.platform     == payload.platform.value,
            SocialAccount.account_name == payload.account_name,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Account '{payload.account_name}' on {payload.platform} is already connected.",
        )

    account = SocialAccount(
        user_id          = current_user.id,
        platform         = payload.platform.value,
        account_name     = payload.account_name,
        access_token     = payload.access_token,
        refresh_token    = payload.refresh_token,
        token_expires_at = payload.token_expires_at,
        is_active        = True,
    )
    db.add(account)
    db.commit()
    db.refresh(account)

    background_tasks.add_task(_fetch_and_update_profile, account.id, payload.platform.value)
    logger.info("User %d connected %s account '%s'.", current_user.id, payload.platform, payload.account_name)
    return account


# ─── OAUTH 2.0 FLOW ───────────────────────────────────────────
@router.get("/oauth/authorize/{platform}")
def oauth_authorize(
    platform:     PlatformEnum,
    current_user: User = Depends(get_current_active_user),
) -> RedirectResponse:
    cfg   = _oauth_config_or_404(platform.value)
    state = _store_oauth_state(current_user.id)    # FIX: uses TTL store instead of raw dict

    params = {
        "client_id":     cfg["client_id"](),
        "redirect_uri":  _redirect_uri(platform.value),
        "scope":         cfg["scope"],
        "response_type": "code",
        "state":         state,
    }
    url = f"{cfg['auth_url']}?{urlencode(params)}"
    return RedirectResponse(url=url)


@router.get("/oauth/callback/{platform}")
async def oauth_callback(
    platform: PlatformEnum,
    code:     str,
    state:    str,
    db:       Session = Depends(get_db),
) -> Dict[str, Any]:
    user_id = _pop_oauth_state(state)              # FIX: uses TTL-aware pop
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid or expired OAuth state.")

    cfg        = _oauth_config_or_404(platform.value)
    token_data = await _exchange_code_for_token(
        token_url     = cfg["token_url"],
        client_id     = cfg["client_id"](),
        client_secret = cfg["client_secret"](),
        code          = code,
        redirect_uri  = _redirect_uri(platform.value),
    )

    access_token  = token_data.get("access_token")
    refresh_token = token_data.get("refresh_token")
    expires_in    = token_data.get("expires_in")
    token_expires_at = (
        datetime.now(timezone.utc) + timedelta(seconds=int(expires_in))
        if expires_in else None
    )

    if platform == PlatformEnum.INSTAGRAM and cfg.get("long_token_url"):
        access_token     = await _instagram_long_lived_token(
            cfg["long_token_url"], cfg["client_secret"](), access_token
        )
        token_expires_at = datetime.now(timezone.utc) + timedelta(days=59)

    profile      = await _fetch_profile(platform, access_token)
    account_name = profile.get("name") or profile.get("username") or "unknown"
    profile_url  = profile.get("profile_url")
    avatar_url   = profile.get("avatar_url")

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    existing = (
        db.query(SocialAccount)
        .filter(
            SocialAccount.user_id      == user_id,
            SocialAccount.platform     == platform.value,
            SocialAccount.account_name == account_name,
        )
        .first()
    )
    if existing:
        existing.access_token     = access_token
        existing.refresh_token    = refresh_token
        existing.token_expires_at = token_expires_at
        existing.is_active        = True
        existing.profile_url      = profile_url
        existing.avatar_url       = avatar_url
        db.commit()
        account_id = existing.id
    else:
        new_account = SocialAccount(
            user_id          = user_id,
            platform         = platform.value,
            account_name     = account_name,
            access_token     = access_token,
            refresh_token    = refresh_token,
            token_expires_at = token_expires_at,
            is_active        = True,
            profile_url      = profile_url,
            avatar_url       = avatar_url,
        )
        db.add(new_account)
        db.commit()
        db.refresh(new_account)
        account_id = new_account.id

    return {
        "message":    f"Successfully connected {platform.value} account '{account_name}'.",
        "account_id": account_id,
        "platform":   platform.value,
    }


# ─── REFRESH TOKEN ────────────────────────────────────────────
@router.post("/{account_id}/refresh-token", response_model=MessageResponse)
async def refresh_account_token(
    account_id:   int,
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> MessageResponse:
    account = _get_owned_account(account_id, current_user.id, db)
    if not account.refresh_token:
        raise HTTPException(status_code=400, detail="No refresh token available.")

    try:
        platform = account.platform if isinstance(account.platform, str) else account.platform.value
        cfg      = _oauth_config_or_404(platform)
        new_tokens = await _refresh_access_token(
            token_url     = cfg["token_url"],
            client_id     = cfg["client_id"](),
            client_secret = cfg["client_secret"](),
            refresh_token = account.refresh_token,
        )
        account.access_token = new_tokens["access_token"]
        if "refresh_token" in new_tokens:
            account.refresh_token = new_tokens["refresh_token"]
        if "expires_in" in new_tokens:
            account.token_expires_at = (
                datetime.now(timezone.utc) + timedelta(seconds=int(new_tokens["expires_in"]))
            )
        db.commit()
        return MessageResponse(message="Access token refreshed successfully.")
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Token refresh failed: {exc}")


# ─── DISCONNECT ───────────────────────────────────────────────
@router.delete("/{account_id}", response_model=MessageResponse)
def disconnect_account(
    account_id:   int,
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> MessageResponse:
    account  = _get_owned_account(account_id, current_user.id, db)
    platform = account.platform
    name     = account.account_name
    db.delete(account)
    db.commit()
    return MessageResponse(message=f"Account '{name}' on {platform} disconnected.")


@router.patch("/{account_id}/toggle", response_model=SocialAccountResponse)
def toggle_account(
    account_id:   int,
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> SocialAccountResponse:
    account           = _get_owned_account(account_id, current_user.id, db)
    account.is_active = not account.is_active
    db.commit()
    db.refresh(account)
    return account


# ─── HELPERS ──────────────────────────────────────────────────
def _get_owned_account(account_id: int, user_id: int, db: Session) -> SocialAccount:
    account = (
        db.query(SocialAccount)
        .filter(SocialAccount.id == account_id, SocialAccount.user_id == user_id)
        .first()
    )
    if not account:
        raise HTTPException(status_code=404, detail="Social account not found.")
    return account


def _oauth_config_or_404(platform: str) -> Dict[str, Any]:
    cfg = _OAUTH_CONFIG.get(platform)
    if not cfg:
        raise HTTPException(status_code=404, detail=f"OAuth not configured for '{platform}'.")
    return cfg


async def _exchange_code_for_token(
    token_url: str, client_id: str, client_secret: str, code: str, redirect_uri: str
) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(token_url, data={
            "client_id":     client_id,
            "client_secret": client_secret,
            "code":          code,
            "redirect_uri":  redirect_uri,
            "grant_type":    "authorization_code",
        })
    resp.raise_for_status()
    return resp.json()


async def _refresh_access_token(
    token_url: str, client_id: str, client_secret: str, refresh_token: str
) -> Dict[str, Any]:
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.post(token_url, data={
            "client_id":     client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type":    "refresh_token",
        })
    resp.raise_for_status()
    return resp.json()


async def _instagram_long_lived_token(url: str, app_secret: str, short_token: str) -> str:
    async with httpx.AsyncClient(timeout=15) as client:
        resp = await client.get(url, params={
            "grant_type":    "ig_exchange_token",
            "client_secret": app_secret,
            "access_token":  short_token,
        })
    resp.raise_for_status()
    return resp.json()["access_token"]


async def _fetch_profile(platform: PlatformEnum, access_token: str) -> Dict[str, Any]:
    try:
        if platform == PlatformEnum.INSTAGRAM:
            async with httpx.AsyncClient(timeout=10) as c:
                r    = await c.get(
                    "https://graph.instagram.com/me",
                    params={"fields": "id,username", "access_token": access_token},
                )
                data = r.json()
                return {"name": data.get("username"), "username": data.get("username")}

        if platform == PlatformEnum.FACEBOOK:
            async with httpx.AsyncClient(timeout=10) as c:
                r    = await c.get(
                    "https://graph.facebook.com/me",
                    params={"fields": "id,name,picture", "access_token": access_token},
                )
                data = r.json()
                return {
                    "name":       data.get("name"),
                    "avatar_url": data.get("picture", {}).get("data", {}).get("url"),
                }

        if platform == PlatformEnum.LINKEDIN:
            async with httpx.AsyncClient(timeout=10) as c:
                r    = await c.get(
                    "https://api.linkedin.com/v2/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                data = r.json()
                return {
                    "name":        data.get("name"),
                    "avatar_url":  data.get("picture"),
                    "profile_url": f"https://linkedin.com/in/{data.get('sub', '')}",
                }

        if platform == PlatformEnum.TWITTER:
            async with httpx.AsyncClient(timeout=10) as c:
                r    = await c.get(
                    "https://api.twitter.com/2/users/me",
                    headers={"Authorization": f"Bearer {access_token}"},
                    params={"user.fields": "name,username,profile_image_url"},
                )
                data = r.json().get("data", {})
                return {
                    "name":        data.get("name"),
                    "username":    data.get("username"),
                    "avatar_url":  data.get("profile_image_url"),
                    "profile_url": f"https://twitter.com/{data.get('username', '')}",
                }
    except Exception as exc:
        logger.warning("Profile fetch failed for %s: %s", platform, exc)
    return {}


async def _fetch_and_update_profile(account_id: int, platform: str) -> None:
    """Background task: enrich account profile data after connect."""
    db = SessionLocal()
    try:
        account = db.query(SocialAccount).filter(SocialAccount.id == account_id).first()
        if not account:
            return
        profile = await _fetch_profile(PlatformEnum(platform), account.access_token)
        if profile.get("avatar_url"):
            account.avatar_url = profile["avatar_url"]
        if profile.get("profile_url"):
            account.profile_url = profile["profile_url"]
        db.commit()
    except Exception as exc:
        logger.warning("Background profile update failed for account %d: %s", account_id, exc)
    finally:
        db.close()