# ═══════════════════════════════════════════════════════════════
# backend/models.py — SQLAlchemy ORM Models
# ═══════════════════════════════════════════════════════════════

from sqlalchemy import (
    Column, Integer, String, Text, DateTime, Boolean, Float,
    ForeignKey, Enum
)
from sqlalchemy.dialects.mysql import JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from backend.database import Base
import enum


# ─── ENUMS ────────────────────────────────────────────────────
class PostStatus(str, enum.Enum):
    DRAFT      = "draft"
    SCHEDULED  = "scheduled"
    PENDING    = "pending"
    PUBLISHED  = "published"
    FAILED     = "failed"
    RETRYING   = "retrying"


class Platform(str, enum.Enum):
    INSTAGRAM = "instagram"
    FACEBOOK  = "facebook"
    LINKEDIN  = "linkedin"
    TWITTER   = "twitter"
    YOUTUBE   = "youtube"
    # FIX: added TIKTOK to match PlatformEnum in schemas.py so DB writes
    # for "tiktok" payloads no longer violate the Enum constraint
    TIKTOK    = "tiktok"


class Language(str, enum.Enum):
    ENGLISH = "en"
    TAMIL   = "ta"


class UserPlan(str, enum.Enum):
    FREE       = "free"
    PRO        = "pro"
    ENTERPRISE = "enterprise"


# ─── USER ─────────────────────────────────────────────────────
class User(Base):
    __tablename__ = "users"

    id             = Column(Integer, primary_key=True, index=True, autoincrement=True)
    first_name     = Column(String(100), nullable=False)
    last_name      = Column(String(100), nullable=False)
    email          = Column(String(255), unique=True, nullable=False, index=True)
    phone          = Column(String(20), nullable=True)
    password_hash  = Column(String(255), nullable=False)
    plan           = Column(Enum(UserPlan), default=UserPlan.FREE)
    is_active      = Column(Boolean, default=True)
    is_verified    = Column(Boolean, default=False)
    is_admin       = Column(Boolean, default=False)
    avatar_url     = Column(String(500), nullable=True)
    timezone       = Column(String(50), default="Asia/Kolkata")
    preferred_lang = Column(Enum(Language), default=Language.ENGLISH)
    brand_tone     = Column(String(50), default="professional")
    sms_enabled    = Column(Boolean, default=True)
    # FIX: added server_default to updated_at so the column is never NULL
    # on first insert, preventing ValidationError in schemas with non-optional updated_at
    created_at     = Column(DateTime(timezone=True), server_default=func.now())
    updated_at     = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    posts                = relationship("Post",          back_populates="user",  cascade="all, delete-orphan")
    platform_connections = relationship("SocialAccount", back_populates="user",  cascade="all, delete-orphan")
    notifications        = relationship("Notification",  back_populates="user",  cascade="all, delete-orphan")
    # FIX: added missing back-reference for AnalyticsSnapshot
    analytics_snapshots  = relationship("AnalyticsSnapshot", back_populates="user", cascade="all, delete-orphan")


# ─── SOCIAL ACCOUNT CONNECTIONS ───────────────────────────────
class SocialAccount(Base):
    __tablename__ = "platform_connections"

    id               = Column(Integer, primary_key=True, autoincrement=True)
    user_id          = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    platform         = Column(Enum(Platform), nullable=False)
    access_token     = Column(Text, nullable=False)
    refresh_token    = Column(Text, nullable=True)
    account_id       = Column(String(255), nullable=True)
    # FIX: account_name is nullable in the model; schemas.py SocialAccountResponse
    # must use Optional[str] for this field (fixed in schemas.py)
    account_name     = Column(String(255), nullable=True)
    profile_url      = Column(String(500), nullable=True)
    avatar_url       = Column(String(500), nullable=True)
    is_active        = Column(Boolean, default=True)
    token_expires_at = Column(DateTime(timezone=True), nullable=True)
    created_at       = Column(DateTime(timezone=True), server_default=func.now())
    updated_at       = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user = relationship("User", back_populates="platform_connections")


# Backwards-compatibility alias
PlatformConnection = SocialAccount


# ─── POST ─────────────────────────────────────────────────────
class Post(Base):
    __tablename__ = "posts"

    id                = Column(Integer, primary_key=True, autoincrement=True, index=True)
    user_id           = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    image_url         = Column(String(500), nullable=True)
    image_local_path  = Column(String(500), nullable=True)
    ai_image_analysis = Column(Text, nullable=True)
    platforms         = Column(JSON, nullable=False)
    language          = Column(Enum(Language), default=Language.ENGLISH)
    scheduled_at      = Column(DateTime(timezone=True), nullable=True)
    publish_now       = Column(Boolean, default=False)
    mobile_number     = Column(String(20), nullable=True)
    sms_on_success    = Column(Boolean, default=True)
    retry_count       = Column(Integer, default=0)
    max_retries       = Column(Integer, default=3)
    n8n_workflow_id   = Column(String(255), nullable=True)
    status            = Column(Enum(PostStatus), default=PostStatus.DRAFT)
    moderation_passed = Column(Boolean, nullable=True)
    moderation_flags  = Column(JSON, nullable=True)
    created_at        = Column(DateTime(timezone=True), server_default=func.now())
    updated_at        = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())

    user         = relationship("User",         back_populates="posts")
    captions     = relationship("PostCaption",  back_populates="post", cascade="all, delete-orphan")
    hashtags     = relationship("PostHashtag",  back_populates="post", cascade="all, delete-orphan")
    publish_logs = relationship("PublishLog",   back_populates="post", cascade="all, delete-orphan")


# ─── POST CAPTIONS ────────────────────────────────────────────
class PostCaption(Base):
    __tablename__ = "post_captions"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    post_id    = Column(Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    platform   = Column(Enum(Platform), nullable=False)
    language   = Column(Enum(Language), nullable=False)
    caption    = Column(Text, nullable=False)
    char_count = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    post = relationship("Post", back_populates="captions")


# ─── HASHTAGS ─────────────────────────────────────────────────
class PostHashtag(Base):
    __tablename__ = "post_hashtags"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    post_id     = Column(Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    tag         = Column(String(100), nullable=False)
    platform    = Column(Enum(Platform), nullable=True)
    is_trending = Column(Boolean, default=False)

    post = relationship("Post", back_populates="hashtags")


# ─── PUBLISH LOGS ─────────────────────────────────────────────
class PublishLog(Base):
    __tablename__ = "publish_logs"

    id               = Column(Integer, primary_key=True, autoincrement=True)
    post_id          = Column(Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=False)
    platform         = Column(Enum(Platform), nullable=False)
    status           = Column(Enum(PostStatus), nullable=False)
    platform_post_id = Column(String(255), nullable=True)
    error_message    = Column(Text, nullable=True)
    attempt          = Column(Integer, default=1)
    published_at     = Column(DateTime(timezone=True), nullable=True)
    sms_sent         = Column(Boolean, default=False)
    created_at       = Column(DateTime(timezone=True), server_default=func.now())

    post = relationship("Post", back_populates="publish_logs")


# ─── NOTIFICATIONS ────────────────────────────────────────────
class Notification(Base):
    __tablename__ = "notifications"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    user_id    = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    type       = Column(String(50), nullable=False)
    message    = Column(Text, nullable=False)
    is_read    = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    user = relationship("User", back_populates="notifications")


# ─── ANALYTICS SNAPSHOT ───────────────────────────────────────
class AnalyticsSnapshot(Base):
    __tablename__ = "analytics_snapshots"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    user_id         = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    post_id         = Column(Integer, ForeignKey("posts.id", ondelete="CASCADE"), nullable=True)
    platform        = Column(Enum(Platform), nullable=False)
    metric_date     = Column(DateTime(timezone=True), nullable=False)
    likes           = Column(Integer, default=0)
    comments        = Column(Integer, default=0)
    shares          = Column(Integer, default=0)
    reach           = Column(Integer, default=0)
    impressions     = Column(Integer, default=0)
    clicks          = Column(Integer, default=0)
    engagement_rate = Column(Float, default=0.0)
    created_at      = Column(DateTime(timezone=True), server_default=func.now())

    # FIX: added ORM relationships that were completely missing; without these,
    # any ORM join through User → AnalyticsSnapshot would raise an error
    user = relationship("User", back_populates="analytics_snapshots")
    post = relationship("Post")