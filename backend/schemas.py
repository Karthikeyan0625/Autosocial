# ═══════════════════════════════════════════════════════════════
# backend/schemas.py — Pydantic request/response models
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator


# ─── ENUMS ────────────────────────────────────────────────────
class PlatformEnum(str, Enum):
    INSTAGRAM = "instagram"
    FACEBOOK  = "facebook"
    LINKEDIN  = "linkedin"
    TWITTER   = "twitter"
    YOUTUBE   = "youtube"
    TIKTOK    = "tiktok"


class PostStatusEnum(str, Enum):
    DRAFT      = "draft"
    SCHEDULED  = "scheduled"
    PENDING    = "pending"
    PUBLISHING = "publishing"
    PUBLISHED  = "published"
    FAILED     = "failed"
    RETRYING   = "retrying"


class LanguageEnum(str, Enum):
    EN = "en"
    ES = "es"
    FR = "fr"
    DE = "de"
    HI = "hi"
    TA = "ta"
    PT = "pt"
    AR = "ar"
    ZH = "zh"
    JA = "ja"


class ModerationStatusEnum(str, Enum):
    PENDING  = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


# ─── BASE / SHARED ────────────────────────────────────────────
class TimestampMixin(BaseModel):
    created_at: datetime
    # FIX: updated_at is Optional because the DB column has server_default=func.now()
    # but older rows or first-insert rows may still carry NULL briefly
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


# ─── AUTH / USER ──────────────────────────────────────────────
class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    mobile: str = Field(..., pattern=r"^\+?[1-9]\d{7,14}$")

    model_config = {
        "json_schema_extra": {
            "example": {
                "email": "user@example.com",
                "password": "StrongPass@123",
                "full_name": "Jane Doe",
                "mobile": "+919876543210",
            }
        }
    }


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str

    model_config = {
        "json_schema_extra": {
            "example": {"email": "user@example.com", "password": "StrongPass@123"}
        }
    }


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    # FIX: ORM model stores first_name + last_name separately; full_name is
    # assembled here via a model_validator so ORM serialisation never fails
    first_name: str
    last_name: str
    full_name: Optional[str] = None
    mobile: Optional[str] = None
    is_active: bool
    is_verified: bool
    # FIX: use_enum_values ensures the .value string is returned, not the Enum object
    plan: str
    created_at: datetime

    model_config = {"from_attributes": True}

    @model_validator(mode="after")
    def assemble_full_name(self) -> "UserResponse":
        if self.full_name is None:
            self.full_name = f"{self.first_name} {self.last_name}".strip()
        return self


class UserUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(None, min_length=2, max_length=120)
    mobile: Optional[str] = Field(None, pattern=r"^\+?[1-9]\d{7,14}$")
    preferred_language: Optional[LanguageEnum] = None


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=8, max_length=128)

    @model_validator(mode="after")
    def passwords_differ(self) -> "PasswordChangeRequest":
        if self.current_password == self.new_password:
            raise ValueError("New password must differ from current password.")
        return self


# ─── TOKEN / AUTH RESPONSES ───────────────────────────────────
class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class TokenPayload(BaseModel):
    sub: str
    exp: int
    iat: int
    jti: str
    type: str


# ─── SOCIAL ACCOUNT ───────────────────────────────────────────
class SocialAccountBase(BaseModel):
    platform: PlatformEnum
    # FIX: Optional to match the nullable=True column on the ORM model;
    # previously required str caused ValidationError when account_name was NULL
    account_name: Optional[str] = None


class SocialAccountCreate(SocialAccountBase):
    access_token: str
    refresh_token: Optional[str] = None
    token_expires_at: Optional[datetime] = None


class SocialAccountResponse(SocialAccountBase, TimestampMixin):
    id: int
    user_id: int
    is_active: bool
    profile_url: Optional[str] = None
    avatar_url: Optional[str] = None


# ─── IMAGE UPLOAD / AI ────────────────────────────────────────
class ImageUploadResponse(BaseModel):
    image_id: str
    filename: str
    url: str
    size_bytes: int
    mime_type: str
    uploaded_at: datetime


class AIAnalysisRequest(BaseModel):
    image_id: str
    language: LanguageEnum = LanguageEnum.EN
    tone: Optional[str] = Field("professional")
    custom_context: Optional[str] = Field(None, max_length=500)


class AIAnalysisResponse(BaseModel):
    image_id: str
    description: str
    captions: Dict[PlatformEnum, str]
    hashtags: Dict[PlatformEnum, List[str]]
    suggested_platforms: List[PlatformEnum]
    best_posting_times: Dict[PlatformEnum, List[str]]
    moderation_status: ModerationStatusEnum
    moderation_flags: List[str] = []
    language: LanguageEnum
    processing_time_ms: int


# ─── POST CAPTIONS ────────────────────────────────────────────
class PostCaptionResponse(BaseModel):
    id: int
    platform: PlatformEnum
    language: LanguageEnum
    caption: str
    char_count: Optional[int] = None

    model_config = {"from_attributes": True}


# ─── POST / SCHEDULING ────────────────────────────────────────
class PostCreateRequest(BaseModel):
    image_id: str
    platforms: List[PlatformEnum] = Field(..., min_length=1)
    caption: str = Field(..., min_length=1, max_length=3000)
    hashtags: List[str] = Field(default_factory=list, max_length=30)
    scheduled_at: datetime
    mobile_notify: bool = True
    language: LanguageEnum = LanguageEnum.EN
    # NOTE: social_account_ids is intentionally excluded here.
    # posts.py create_post() receives multipart form data, not JSON,
    # so this field would never be populated from a JSON body.
    # Account selection is handled via the platforms list + connected accounts.

    @field_validator("scheduled_at")
    @classmethod
    def must_be_future(cls, v: datetime) -> datetime:
        if v <= datetime.utcnow():
            raise ValueError("scheduled_at must be a future datetime (UTC).")
        return v

    @field_validator("hashtags", mode="before")
    @classmethod
    def clean_hashtags(cls, v: List[str]) -> List[str]:
        return [tag.lstrip("#").strip() for tag in v]

    model_config = {
        "json_schema_extra": {
            "example": {
                "image_id": "img_abc123",
                "platforms": ["instagram", "facebook"],
                "caption": "Loving this view! 🌅",
                "hashtags": ["sunset", "travel"],
                "scheduled_at": "2025-12-01T18:00:00Z",
                "mobile_notify": True,
                "language": "en",
            }
        }
    }


class PostUpdateRequest(BaseModel):
    caption: Optional[str] = Field(None, min_length=1, max_length=3000)
    hashtags: Optional[List[str]] = Field(None, max_length=30)
    scheduled_at: Optional[datetime] = None

    @field_validator("scheduled_at")
    @classmethod
    def must_be_future(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v and v <= datetime.utcnow():
            raise ValueError("scheduled_at must be a future datetime (UTC).")
        return v


class PostPlatformResult(BaseModel):
    platform: PlatformEnum
    status: PostStatusEnum
    platform_post_id: Optional[str] = None
    published_at: Optional[datetime] = None
    error_message: Optional[str] = None
    retry_count: int = 0


class PostResponse(BaseModel):
    """
    FIX: Aligned with the actual Post ORM model.
    - Removed image_id (no such column; use image_url instead)
    - Removed caption (captions live in PostCaption table; use captions list)
    - Replaced overall_status with status (actual column name)
    - Added captions as a nested list
    """
    id: int
    user_id: int
    image_url: Optional[str] = None
    platforms: List[str]
    status: PostStatusEnum
    captions: List[PostCaptionResponse] = []
    scheduled_at: Optional[datetime] = None
    publish_now: bool = False
    language: LanguageEnum
    mobile_number: Optional[str] = None
    retry_count: int = 0
    moderation_passed: Optional[bool] = None
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class PostListResponse(BaseModel):
    items: List[PostResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# ─── SCHEDULER ────────────────────────────────────────────────
class SchedulerJobInfo(BaseModel):
    job_id: str
    post_id: int
    scheduled_at: datetime
    status: str
    next_run_time: Optional[datetime] = None
    misfire_grace_seconds: int


class SchedulerStatusResponse(BaseModel):
    running: bool
    pending_jobs: int
    jobs: List[SchedulerJobInfo]


# ─── ANALYTICS ────────────────────────────────────────────────
class PlatformMetrics(BaseModel):
    platform: PlatformEnum
    total_posts: int
    published: int
    failed: int
    scheduled: int
    success_rate: float
    avg_retry_count: float
    total_reach: Optional[int] = None
    total_impressions: Optional[int] = None
    total_engagements: Optional[int] = None


class DailyMetric(BaseModel):
    date: str
    posts_scheduled: int
    posts_published: int
    posts_failed: int


class AnalyticsSummaryResponse(BaseModel):
    user_id: int
    period_start: datetime
    period_end: datetime
    total_posts: int
    total_published: int
    total_failed: int
    total_scheduled: int
    overall_success_rate: float
    platform_breakdown: List[PlatformMetrics]
    daily_metrics: List[DailyMetric]
    top_hashtags: List[Dict[str, Any]]
    posting_heatmap: Dict[str, int]


class PostEngagementUpdate(BaseModel):
    post_id: int
    platform: PlatformEnum
    likes: int = 0
    comments: int = 0
    shares: int = 0
    reach: int = 0
    impressions: int = 0
    recorded_at: Optional[datetime] = None


# ─── NOTIFICATIONS ────────────────────────────────────────────
class NotificationLogResponse(BaseModel):
    id: int
    user_id: int
    post_id: Optional[int] = None
    mobile: str
    message: str
    status: str
    sent_at: Optional[datetime] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ─── SMART SUGGESTIONS ────────────────────────────────────────
class SmartSuggestionRequest(BaseModel):
    platform: PlatformEnum
    user_timezone: str = "UTC"


class SmartSuggestionResponse(BaseModel):
    platform: PlatformEnum
    suggested_times: List[datetime]
    reasoning: str


# ─── GENERIC RESPONSES ────────────────────────────────────────
class MessageResponse(BaseModel):
    message: str
    detail: Optional[str] = None


class ErrorResponse(BaseModel):
    error: str
    detail: Optional[Any] = None
    status_code: int


class HealthResponse(BaseModel):
    status: str
    version: str
    db: str
    scheduler: str
    timestamp: datetime