# ═══════════════════════════════════════════════════════════════
# backend/routers/auth.py — Authentication endpoints
# ═══════════════════════════════════════════════════════════════

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.orm import Session

# FIX: import get_db from dependencies (the single canonical source),
# not from database — the one in database.py was removed entirely.
from backend.dependencies import get_current_active_user, get_db

from backend.models import User, UserPlan
from backend.config import settings
# FIX: use security.py functions for all JWT/password work so there is
# one implementation, one set of claims (including "type"), and one
# revocation-aware flow — the old local duplicates are deleted.
from backend.security import (
    create_access_token,
    create_refresh_token,
    hash_password,
    verify_password,
)

router = APIRouter()


# ─── Request / Response Schemas ───────────────────────────────
# These are auth-router-specific shapes.
# Generic UserResponse lives in schemas.py; this one is kept lean
# and avoids the first_name/last_name vs full_name mismatch by
# returning both fields explicitly.

class RegisterRequest(BaseModel):
    first_name: str
    last_name:  str
    email:      EmailStr
    phone:      Optional[str] = None
    password:   str


class LoginResponse(BaseModel):
    access_token:  str
    refresh_token: str
    token_type:    str = "bearer"
    expires_in:    int
    user_id:       int
    email:         str
    full_name:     str
    plan:          str


class MeResponse(BaseModel):
    id:         int
    first_name: str
    last_name:  str
    full_name:  str
    email:      str
    phone:      Optional[str] = None
    plan:       str
    is_active:  bool
    is_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── Endpoints ────────────────────────────────────────────────
@router.post("/register", response_model=LoginResponse, status_code=201)
async def register(data: RegisterRequest, db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email already registered")

    user = User(
        first_name    = data.first_name,
        last_name     = data.last_name,
        email         = data.email,
        phone         = data.phone,
        password_hash = hash_password(data.password),
        plan          = UserPlan.FREE,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # FIX: create_access_token from security.py returns (token, expires_in)
    # and always sets the "type": "access" claim required by decode_token()
    access_token, expires_in = create_access_token(user.id)
    refresh_token, _         = create_refresh_token(user.id)

    return LoginResponse(
        access_token  = access_token,
        refresh_token = refresh_token,
        expires_in    = expires_in,
        user_id       = user.id,
        email         = user.email,
        full_name     = f"{user.first_name} {user.last_name}",
        plan          = user.plan.value,
    )


@router.post("/login", response_model=LoginResponse)
async def login(
    form: OAuth2PasswordRequestForm = Depends(),
    db:   Session = Depends(get_db),
):
    user = db.query(User).filter(User.email == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")

    access_token, expires_in = create_access_token(user.id)
    refresh_token, _         = create_refresh_token(user.id)

    return LoginResponse(
        access_token  = access_token,
        refresh_token = refresh_token,
        expires_in    = expires_in,
        user_id       = user.id,
        email         = user.email,
        full_name     = f"{user.first_name} {user.last_name}",
        plan          = user.plan.value,
    )


@router.get("/me", response_model=MeResponse)
async def get_me(current_user: User = Depends(get_current_active_user)):
    # FIX: plan is an Enum; return .value so Pydantic gets a plain string
    return MeResponse(
        id          = current_user.id,
        first_name  = current_user.first_name,
        last_name   = current_user.last_name,
        full_name   = f"{current_user.first_name} {current_user.last_name}",
        email       = current_user.email,
        phone       = current_user.phone,
        plan        = current_user.plan.value,
        is_active   = current_user.is_active,
        is_verified = current_user.is_verified,
        created_at  = current_user.created_at,
    )

# ─── Google OAuth ─────────────────────────────────────────────
import httpx
from fastapi.responses import RedirectResponse

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"


@router.get("/google")
async def google_login():
    """Redirect user to Google OAuth consent screen."""
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="Google OAuth not configured")

    from urllib.parse import urlencode
    params = urlencode({
        "client_id":     settings.GOOGLE_CLIENT_ID,
        "redirect_uri":  f"{settings.APP_BASE_URL}/api/v1/auth/google/callback",
        "response_type": "code",
        "scope":         "openid email profile",
        "access_type":   "offline",
        "prompt":        "select_account",
    })
    return RedirectResponse(url=f"{GOOGLE_AUTH_URL}?{params}")


@router.get("/google/callback")
async def google_callback(code: str, db: Session = Depends(get_db)):
    """Handle Google OAuth callback — exchange code for tokens, create/login user."""
    if not settings.GOOGLE_CLIENT_ID:
        raise HTTPException(status_code=500, detail="Google OAuth not configured")

    # 1. Exchange code for Google access token
    async with httpx.AsyncClient(timeout=15.0) as client:
        token_resp = await client.post(
            GOOGLE_TOKEN_URL,
            data={
                "code":          code,
                "client_id":     settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri":  f"{settings.APP_BASE_URL}/api/v1/auth/google/callback",
                "grant_type":    "authorization_code",
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to get Google token: {token_resp.status_code} — {token_resp.text}"
            )

        google_token = token_resp.json().get("access_token")

        # 2. Get user info from Google
        userinfo_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {google_token}"}
        )
        if userinfo_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to get Google user info")

        guser = userinfo_resp.json()

    # 3. Find or create user in DB
    email      = guser.get("email")
    first_name = guser.get("given_name", "")
    last_name  = guser.get("family_name", "")

    if not email:
        raise HTTPException(status_code=400, detail="Google account has no email")

    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            first_name    = first_name,
            last_name     = last_name,
            email         = email,
            password_hash = hash_password(guser.get("id", "google_oauth")),
            plan          = UserPlan.FREE,
            is_verified   = True,  # Google already verified the email
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    # 4. Create our JWT tokens
    access_token, expires_in = create_access_token(user.id)
    refresh_token, _         = create_refresh_token(user.id)

    # 5. Redirect to frontend with tokens in URL
    frontend_url = (
        f"http://localhost:3000"
        f"?access_token={access_token}"
        f"&refresh_token={refresh_token}"
        f"&user_id={user.id}"
        f"&email={user.email}"
        f"&full_name={user.first_name}+{user.last_name}"
    )
    return RedirectResponse(url=frontend_url)


# ─── Instagram OAuth ──────────────────────────────────────────
@router.get("/instagram")
async def instagram_login():
    """Redirect user to Facebook/Instagram OAuth consent screen."""
    if not settings.INSTAGRAM_CLIENT_ID:
        raise HTTPException(status_code=500, detail="Instagram OAuth not configured")

    from urllib.parse import urlencode
    params = urlencode({
        "client_id":     settings.INSTAGRAM_CLIENT_ID,
        "redirect_uri":  f"{settings.APP_BASE_URL}/api/v1/auth/instagram/callback",
        "scope":         "pages_show_list,instagram_content_publish,pages_read_engagement,pages_manage_posts",
        "response_type": "code",
    })
    return RedirectResponse(url=f"https://www.facebook.com/dialog/oauth?{params}")


@router.get("/instagram/callback")
async def instagram_callback(code: str, db: Session = Depends(get_db)):
    """Handle Instagram OAuth callback."""
    if not settings.INSTAGRAM_CLIENT_ID:
        raise HTTPException(status_code=500, detail="Instagram OAuth not configured")

    async with httpx.AsyncClient() as client:
        # 1. Exchange code for access token
        token_resp = await client.get(
            "https://graph.facebook.com/v19.0/oauth/access_token",
            params={
                "client_id":     settings.INSTAGRAM_CLIENT_ID,
                "client_secret": settings.INSTAGRAM_CLIENT_SECRET,
                "redirect_uri":  f"{settings.APP_BASE_URL}/api/v1/auth/instagram/callback",
                "code":          code,
            }
        )
        if token_resp.status_code != 200:
            raise HTTPException(status_code=400, detail=f"Failed to get Instagram token: {token_resp.text}")

        token_data   = token_resp.json()
        access_token = token_data.get("access_token")

        # 2. Get Facebook Pages
        pages_resp = await client.get(
            "https://graph.facebook.com/v19.0/me/accounts",
            params={"access_token": access_token}
        )
        pages_data = pages_resp.json()
        pages      = pages_data.get("data", [])

        if not pages:
            raise HTTPException(status_code=400, detail="No Facebook Pages found. Please create a Facebook Page linked to your Instagram Business account.")

        # Use first page
        page             = pages[0]
        page_access_token = page.get("access_token")
        page_id          = page.get("id")

        # 3. Get Instagram Business Account ID
        ig_resp = await client.get(
            f"https://graph.facebook.com/v19.0/{page_id}",
            params={
                "fields":       "instagram_business_account",
                "access_token": page_access_token,
            }
        )
        ig_data    = ig_resp.json()
        ig_account = ig_data.get("instagram_business_account", {})
        ig_user_id = ig_account.get("id")

        if not ig_user_id:
            raise HTTPException(status_code=400, detail="No Instagram Business Account linked to this Facebook Page.")

    # 4. Redirect to frontend with Instagram credentials
    frontend_url = (
        f"http://localhost:3000"
        f"?instagram_connected=true"
        f"&ig_user_id={ig_user_id}"
        f"&ig_token={page_access_token}"
        f"&page_id={page_id}"
    )
    return RedirectResponse(url=frontend_url)

# ─── LinkedIn OAuth ───────────────────────────────────────────
LINKEDIN_AUTH_URL  = "https://www.linkedin.com/oauth/v2/authorization"
LINKEDIN_TOKEN_URL = "https://www.linkedin.com/oauth/v2/accessToken"
LINKEDIN_USER_URL  = "https://api.linkedin.com/v2/userinfo"

LINKEDIN_CLIENT_ID     = settings.LINKEDIN_CLIENT_ID
LINKEDIN_CLIENT_SECRET = settings.LINKEDIN_CLIENT_SECRET


@router.get("/linkedin")
async def linkedin_login():
    from urllib.parse import urlencode
    params = urlencode({
        "response_type": "code",
        "client_id":     LINKEDIN_CLIENT_ID,
        "redirect_uri":  f"{settings.APP_BASE_URL}/api/v1/auth/linkedin/callback",
        "scope":         "openid profile email w_member_social",
    })
    return RedirectResponse(url=f"{LINKEDIN_AUTH_URL}?{params}")


@router.get("/linkedin/callback")
async def linkedin_callback(code: str, db: Session = Depends(get_db)):
    async with httpx.AsyncClient(timeout=15.0) as client:
        # 1. Exchange code for access token
        token_resp = await client.post(
            LINKEDIN_TOKEN_URL,
            data={
                "grant_type":    "authorization_code",
                "code":          code,
                "redirect_uri":  f"{settings.APP_BASE_URL}/api/v1/auth/linkedin/callback",
                "client_id":     LINKEDIN_CLIENT_ID,
                "client_secret": LINKEDIN_CLIENT_SECRET,
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=400,
                detail=f"Failed to get LinkedIn token: {token_resp.text}"
            )
        linkedin_token = token_resp.json().get("access_token")

        # 2. Get user info
        userinfo_resp = await client.get(
            LINKEDIN_USER_URL,
            headers={"Authorization": f"Bearer {linkedin_token}"},
        )
        if userinfo_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to get LinkedIn user info")

        luser = userinfo_resp.json()

    # 3. Find or create user
    email      = luser.get("email")
    first_name = luser.get("given_name", "")
    last_name  = luser.get("family_name", "")
    sub        = luser.get("sub", "")  # LinkedIn person URN id

    if not email:
        raise HTTPException(status_code=400, detail="LinkedIn account has no email")

    user = db.query(User).filter(User.email == email).first()
    if not user:
        user = User(
            first_name    = first_name,
            last_name     = last_name,
            email         = email,
            password_hash = hash_password(sub or "linkedin_oauth"),
            plan          = UserPlan.FREE,
            is_verified   = True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    # 4. Create JWT tokens
    access_token, expires_in = create_access_token(user.id)
    refresh_token, _         = create_refresh_token(user.id)

    # 5. Redirect to frontend
    author_urn = f"urn:li:person:{sub}"
    frontend_url = (
        f"http://localhost:3000"
        f"?access_token={access_token}"
        f"&refresh_token={refresh_token}"
        f"&user_id={user.id}"
        f"&email={user.email}"
        f"&full_name={user.first_name}+{user.last_name}"
        f"&linkedin_token={linkedin_token}"
        f"&linkedin_urn={author_urn}"
    )
    return RedirectResponse(url=frontend_url)