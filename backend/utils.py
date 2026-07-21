"""
utils.py
AutoSocial AI — Shared utility helpers
Place at: autosocial/utils.py
"""

import re
import uuid
import hashlib
import hmac
import base64
import logging
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional
from zoneinfo import ZoneInfo

from PIL import Image
import io

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# String helpers
# ─────────────────────────────────────────────

def slugify(text: str) -> str:
    """Convert text to a URL-safe slug."""
    text = unicodedata.normalize("NFKD", text)
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "-", text)


def truncate(text: str, max_len: int = 280, suffix: str = "…") -> str:
    """Truncate text to max_len characters, appending suffix if cut."""
    if len(text) <= max_len:
        return text
    return text[: max_len - len(suffix)].rstrip() + suffix


def strip_html(html: str) -> str:
    """Remove HTML tags from a string."""
    return re.sub(r"<[^>]+>", "", html)


def extract_hashtags(text: str) -> list[str]:
    """Return a list of hashtags found in text (without #)."""
    return re.findall(r"#(\w+)", text)


def extract_mentions(text: str) -> list[str]:
    """Return a list of @mentions found in text (without @)."""
    return re.findall(r"@(\w+)", text)


def extract_urls(text: str) -> list[str]:
    """Return a list of URLs found in text."""
    pattern = r"https?://[^\s]+"
    return re.findall(pattern, text)


def count_words(text: str) -> int:
    return len(text.split())


# ─────────────────────────────────────────────
# ID / token helpers
# ─────────────────────────────────────────────

def generate_uuid() -> str:
    return str(uuid.uuid4())


def generate_short_id(length: int = 8) -> str:
    """Generate a random URL-safe short ID."""
    raw = uuid.uuid4().bytes
    encoded = base64.urlsafe_b64encode(raw).decode("ascii")
    return encoded[:length]


def hash_string(value: str, salt: str = "") -> str:
    """SHA-256 hash of a string, optionally salted."""
    combined = (value + salt).encode("utf-8")
    return hashlib.sha256(combined).hexdigest()


def verify_hmac_signature(payload: bytes, secret: str, signature: str) -> bool:
    """Verify an HMAC-SHA256 signature (used for webhook validation)."""
    expected = hmac.new(
        secret.encode("utf-8"), payload, hashlib.sha256
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


# ─────────────────────────────────────────────
# DateTime helpers
# ─────────────────────────────────────────────

def utcnow() -> datetime:
    """Return current UTC datetime (timezone-aware)."""
    return datetime.now(timezone.utc)


def to_utc(dt: datetime, from_tz: str = "Asia/Kolkata") -> datetime:
    """Convert a naive or local datetime to UTC."""
    if dt.tzinfo is None:
        local_tz = ZoneInfo(from_tz)
        dt = dt.replace(tzinfo=local_tz)
    return dt.astimezone(timezone.utc)


def format_datetime(dt: datetime, fmt: str = "%Y-%m-%d %H:%M:%S UTC") -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.strftime(fmt)


def human_time_diff(dt: datetime) -> str:
    """Return human-readable time difference from now (e.g. '3 hours ago')."""
    now = utcnow()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    diff = now - dt
    seconds = int(diff.total_seconds())

    if seconds < 60:
        return f"{seconds} second{'s' if seconds != 1 else ''} ago"
    minutes = seconds // 60
    if minutes < 60:
        return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
    hours = minutes // 60
    if hours < 24:
        return f"{hours} hour{'s' if hours != 1 else ''} ago"
    days = hours // 24
    if days < 30:
        return f"{days} day{'s' if days != 1 else ''} ago"
    months = days // 30
    return f"{months} month{'s' if months != 1 else ''} ago"


# ─────────────────────────────────────────────
# Image helpers
# ─────────────────────────────────────────────

PLATFORM_SIZES: dict[str, tuple[int, int]] = {
    "instagram_square": (1080, 1080),
    "instagram_portrait": (1080, 1350),
    "instagram_landscape": (1080, 566),
    "instagram_story": (1080, 1920),
    "facebook_post": (1200, 630),
    "facebook_story": (1080, 1920),
    "linkedin_post": (1200, 628),
    "twitter_card": (1200, 675),
}


def resize_image_for_platform(
    image_bytes: bytes,
    platform_key: str,
    output_format: str = "JPEG",
) -> bytes:
    """
    Resize an image to the recommended dimensions for a given platform.
    Returns the resized image as bytes.
    """
    if platform_key not in PLATFORM_SIZES:
        raise ValueError(
            f"Unknown platform key '{platform_key}'. "
            f"Available: {list(PLATFORM_SIZES.keys())}"
        )
    target_w, target_h = PLATFORM_SIZES[platform_key]

    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img = img.resize((target_w, target_h), Image.LANCZOS)

    buf = io.BytesIO()
    img.save(buf, format=output_format, quality=90, optimize=True)
    return buf.getvalue()


def get_image_dimensions(image_bytes: bytes) -> tuple[int, int]:
    img = Image.open(io.BytesIO(image_bytes))
    return img.size  # (width, height)


def image_to_base64(image_bytes: bytes) -> str:
    return base64.b64encode(image_bytes).decode("utf-8")


def base64_to_image(b64_string: str) -> bytes:
    return base64.b64decode(b64_string)


# ─────────────────────────────────────────────
# Platform-specific validators
# ─────────────────────────────────────────────

PLATFORM_CHAR_LIMITS: dict[str, int] = {
    "instagram": 2200,
    "facebook": 63206,
    "linkedin": 3000,
    "twitter": 280,
}


def validate_post_length(content: str, platform: str) -> tuple[bool, int]:
    """
    Check if content fits within a platform's character limit.
    Returns (is_valid, chars_remaining).
    """
    limit = PLATFORM_CHAR_LIMITS.get(platform.lower())
    if limit is None:
        raise ValueError(f"Unknown platform: {platform}")
    remaining = limit - len(content)
    return remaining >= 0, remaining


def sanitize_caption(caption: str, platform: str) -> str:
    """Trim caption to platform limit and clean up trailing whitespace."""
    limit = PLATFORM_CHAR_LIMITS.get(platform.lower(), 280)
    caption = caption.strip()
    if len(caption) > limit:
        caption = truncate(caption, limit)
    return caption


# ─────────────────────────────────────────────
# Pagination helper
# ─────────────────────────────────────────────

def paginate(
    items: list[Any],
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Slice a list into a page and return pagination metadata."""
    page = max(1, page)
    page_size = max(1, min(page_size, 100))
    total = len(items)
    total_pages = (total + page_size - 1) // page_size
    start = (page - 1) * page_size
    end = start + page_size
    return {
        "data": items[start:end],
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": total_pages,
        "has_next": page < total_pages,
        "has_prev": page > 1,
    }


# ─────────────────────────────────────────────
# Response builders
# ─────────────────────────────────────────────

def success_response(
    data: Any = None,
    message: str = "Success",
    meta: Optional[dict] = None,
) -> dict:
    payload: dict[str, Any] = {"success": True, "message": message}
    if data is not None:
        payload["data"] = data
    if meta:
        payload["meta"] = meta
    return payload


def error_response(message: str, code: Optional[str] = None) -> dict:
    payload: dict[str, Any] = {"success": False, "message": message}
    if code:
        payload["error_code"] = code
    return payload


# ─────────────────────────────────────────────
# Logging helpers
# ─────────────────────────────────────────────

def log_event(event: str, user_id: Optional[int] = None, **kwargs: Any) -> None:
    """Structured log line for key application events."""
    parts = [f"event={event}"]
    if user_id:
        parts.append(f"user_id={user_id}")
    for k, v in kwargs.items():
        parts.append(f"{k}={v}")
    logger.info(" | ".join(parts))


# ─────────────────────────────────────────────
# Misc
# ─────────────────────────────────────────────

def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def flatten(nested: list[list[Any]]) -> list[Any]:
    return [item for sublist in nested for item in sublist]


def chunk(lst: list[Any], size: int) -> list[list[Any]]:
    """Split a list into chunks of given size."""
    return [lst[i : i + size] for i in range(0, len(lst), size)]
