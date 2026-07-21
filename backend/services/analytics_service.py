# analytics_service.py
# Location: autosocial_ai/app/services/analytics_service.py
# Business logic for analytics — aggregations, smart insights, heatmaps, and export.

from __future__ import annotations

import csv
import io
import json
import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, and_
from sqlalchemy.orm import Session

from backend.models import Post, Platform, User

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────

PLATFORM_PEAK_HOURS: Dict[str, List[int]] = {
    "instagram": [8, 11, 17, 19, 21],
    "facebook":  [9, 13, 15, 19],
    "linkedin":  [8, 10, 12, 17],
    "twitter":   [8, 12, 17, 22],
    "tiktok":    [7, 15, 19, 21],
}

ENGAGEMENT_WEIGHTS = {
    "shares":   3.0,
    "comments": 2.0,
    "likes":    1.0,
    "saves":    1.5,
    "clicks":   1.0,
}


# ─────────────────────────────────────────────
# AGGREGATION HELPERS
# ─────────────────────────────────────────────

def get_posts_in_range(
    db: Session,
    user_id: int,
    start: datetime,
    end: datetime,
    platform: Optional[str] = None,
) -> List[Post]:
    """Fetch user posts within a UTC datetime range, optionally filtered by platform."""
    query = (
        db.query(Post)
        .filter(
            Post.user_id == user_id,
            Post.created_at >= start,
            Post.created_at <= end,
        )
    )
    if platform:
        # Filter to posts that have a platform row matching the platform
        query = query.join(Platform, Platform.post_id == Post.id).filter(
            Platform.platform == platform
        )
    return query.all()


def get_platform_rows(
    db: Session,
    post_ids: List[int],
    platform: Optional[str] = None,
) -> List[Platform]:
    query = db.query(Platform).filter(Platform.post_id.in_(post_ids))
    if platform:
        query = query.filter(Platform.platform == platform)
    return query.all()


# ─────────────────────────────────────────────
# CORE METRICS
# ─────────────────────────────────────────────

def compute_overview(
    posts: List[Post],
    platform_rows: List[Platform],
) -> Dict[str, Any]:
    """
    Compute high-level aggregated metrics from pre-fetched post and platform data.
    """
    total     = len(posts)
    published = sum(1 for p in posts if p.overall_status == "published")
    failed    = sum(1 for p in posts if p.overall_status == "failed")
    scheduled = sum(1 for p in posts if p.overall_status in ("scheduled", "retrying"))

    total_reach       = sum(getattr(pp, "reach",       0) or 0 for pp in platform_rows)
    total_impressions = sum(getattr(pp, "impressions", 0) or 0 for pp in platform_rows)
    total_likes       = sum(getattr(pp, "likes",       0) or 0 for pp in platform_rows)
    total_comments    = sum(getattr(pp, "comments",    0) or 0 for pp in platform_rows)
    total_shares      = sum(getattr(pp, "shares",      0) or 0 for pp in platform_rows)
    total_engagements = total_likes + total_comments + total_shares

    engagement_rate = (
        round(total_engagements / total_reach * 100, 3)
        if total_reach > 0 else 0.0
    )

    return {
        "total_posts":        total,
        "published":          published,
        "failed":             failed,
        "scheduled":          scheduled,
        "success_rate":       _safe_pct(published, total),
        "total_reach":        total_reach,
        "total_impressions":  total_impressions,
        "total_likes":        total_likes,
        "total_comments":     total_comments,
        "total_shares":       total_shares,
        "total_engagements":  total_engagements,
        "engagement_rate":    engagement_rate,
    }


def compute_platform_breakdown(
    platform_rows: List[Platform],
) -> List[Dict[str, Any]]:
    """Return per-platform aggregated metrics."""
    buckets: Dict[str, Dict[str, Any]] = defaultdict(lambda: {
        "total": 0, "published": 0, "failed": 0, "scheduled": 0,
        "retry_sum": 0, "reach": 0, "impressions": 0,
        "likes": 0, "comments": 0, "shares": 0,
    })

    for pp in platform_rows:
        m = buckets[pp.platform]
        m["total"] += 1
        if pp.status == "published":
            m["published"] += 1
        elif pp.status == "failed":
            m["failed"] += 1
        else:
            m["scheduled"] += 1

        for field in ("reach", "impressions", "likes", "comments", "shares"):
            m[field] += getattr(pp, field, 0) or 0
        m["retry_sum"] += getattr(pp, "retry_count", 0) or 0

    result = []
    for platform, m in buckets.items():
        total_eng = m["likes"] + m["comments"] + m["shares"]
        result.append({
            "platform":        platform,
            "total_posts":     m["total"],
            "published":       m["published"],
            "failed":          m["failed"],
            "scheduled":       m["scheduled"],
            "success_rate":    _safe_pct(m["published"], m["total"]),
            "avg_retry_count": round(m["retry_sum"] / max(m["total"], 1), 2),
            "total_reach":     m["reach"],
            "total_impressions": m["impressions"],
            "total_likes":     m["likes"],
            "total_comments":  m["comments"],
            "total_shares":    m["shares"],
            "total_engagements": total_eng,
            "engagement_rate": round(total_eng / max(m["reach"], 1) * 100, 3),
        })
    return sorted(result, key=lambda x: x["total_posts"], reverse=True)


def compute_daily_metrics(posts: List[Post]) -> List[Dict[str, Any]]:
    """Build a time-series daily breakdown of scheduling / publishing activity."""
    daily: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"scheduled": 0, "published": 0, "failed": 0}
    )
    for p in posts:
        day = p.created_at.strftime("%Y-%m-%d")
        daily[day]["scheduled"] += 1
        if p.overall_status == "published":
            daily[day]["published"] += 1
        elif p.overall_status == "failed":
            daily[day]["failed"] += 1

    return [
        {
            "date":            day,
            "posts_scheduled": v["scheduled"],
            "posts_published": v["published"],
            "posts_failed":    v["failed"],
        }
        for day, v in sorted(daily.items())
    ]


def compute_hashtag_frequency(posts: List[Post], top_n: int = 20) -> List[Dict[str, Any]]:
    """Count hashtag usage across all posts and return top N."""
    freq: Dict[str, int] = defaultdict(int)
    for p in posts:
        tags = p.hashtags or []
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",")]
        for tag in tags:
            tag = tag.strip().lstrip("#")
            if tag:
                freq[tag] += 1

    return [
        {"hashtag": tag, "count": cnt, "rank": rank + 1}
        for rank, (tag, cnt) in enumerate(
            sorted(freq.items(), key=lambda x: x[1], reverse=True)[:top_n]
        )
    ]


def compute_posting_heatmap(posts: List[Post]) -> Dict[str, int]:
    """
    Build an hourly heatmap of posting activity.
    Returns a dict mapping "HH:00" → count.
    """
    heatmap: Dict[str, int] = defaultdict(int)
    for p in posts:
        dt = p.scheduled_at or p.created_at
        if dt:
            key = dt.strftime("%H:00")
            heatmap[key] += 1
    return dict(sorted(heatmap.items()))


def compute_weekday_heatmap(posts: List[Post]) -> Dict[str, int]:
    """
    Build a weekday posting heatmap.
    Returns {"Monday": 12, "Tuesday": 8, ...}
    """
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    heatmap = {d: 0 for d in days}
    for p in posts:
        dt = p.scheduled_at or p.created_at
        if dt:
            heatmap[days[dt.weekday()] ] += 1
    return heatmap


def compute_post_score(platform_row: Platform) -> float:
    """
    Compute a weighted engagement score for a single Platform row.
    Higher score = better-performing post.
    """
    score = 0.0
    for field, weight in ENGAGEMENT_WEIGHTS.items():
        score += (getattr(platform_row, field, 0) or 0) * weight
    return round(score, 2)


def get_top_performing_posts(
    db: Session,
    user_id: int,
    days: int = 30,
    limit: int = 5,
    platform: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Return the top-scoring posts by weighted engagement."""
    start = _utc_now() - timedelta(days=days)
    end   = _utc_now()
    posts = get_posts_in_range(db, user_id, start, end, platform)
    post_ids = [p.id for p in posts]
    if not post_ids:
        return []

    platform_rows = get_platform_rows(db, post_ids, platform)
    post_map = {p.id: p for p in posts}

    scored = []
    for pp in platform_rows:
        if pp.status != "published":
            continue
        score = compute_post_score(pp)
        post  = post_map.get(pp.post_id)
        if post:
            scored.append({
                "post_id":       pp.post_id,
                "platform":      pp.platform,
                "score":         score,
                "caption":       (post.caption or "")[:120],
                "scheduled_at":  post.scheduled_at,
                "likes":         getattr(pp, "likes",       0) or 0,
                "comments":      getattr(pp, "comments",    0) or 0,
                "shares":        getattr(pp, "shares",      0) or 0,
                "reach":         getattr(pp, "reach",       0) or 0,
                "impressions":   getattr(pp, "impressions", 0) or 0,
            })

    return sorted(scored, key=lambda x: x["score"], reverse=True)[:limit]


# ─────────────────────────────────────────────
# SMART POSTING SUGGESTIONS
# ─────────────────────────────────────────────

def suggest_best_posting_times(
    db: Session,
    user_id: int,
    platform: str,
    timezone_offset_hours: int = 0,
    lookahead_days: int = 7,
) -> List[Dict[str, Any]]:
    """
    Suggest optimal posting times based on:
    1. The user's historical engagement heatmap (if enough data exists)
    2. Platform-wide peak-hour defaults as fallback

    Returns a list of suggested datetime windows for the next `lookahead_days` days.
    """
    # Pull user's historical data
    start = _utc_now() - timedelta(days=90)
    posts = get_posts_in_range(db, user_id, start, _utc_now(), platform)

    if len(posts) >= 10:
        # Use personal heatmap
        heatmap = compute_posting_heatmap(posts)
        # Pick top 3 hours by post volume
        top_hours = sorted(heatmap.items(), key=lambda x: x[1], reverse=True)[:3]
        best_hours = [int(h.split(":")[0]) for h, _ in top_hours]
        source = "personal_history"
    else:
        best_hours = PLATFORM_PEAK_HOURS.get(platform, [9, 13, 18])[:3]
        source     = "platform_defaults"

    # Generate time slots for the next N days
    suggestions = []
    base = _utc_now().replace(minute=0, second=0, microsecond=0)
    for day_offset in range(lookahead_days):
        for hour in best_hours:
            slot = base + timedelta(days=day_offset)
            slot = slot.replace(hour=hour)
            if slot > _utc_now() + timedelta(minutes=5):   # must be in the future
                suggestions.append({
                    "suggested_at":    slot.isoformat(),
                    "hour_utc":        hour,
                    "hour_local":      (hour + timezone_offset_hours) % 24,
                    "platform":        platform,
                    "confidence":      "high" if source == "personal_history" else "medium",
                    "source":          source,
                })

    return suggestions[:10]


def compute_growth_trend(
    posts_current:  List[Post],
    posts_previous: List[Post],
    platform_rows_current:  List[Platform],
    platform_rows_previous: List[Platform],
) -> Dict[str, Any]:
    """
    Compare two time periods and return percentage changes for key metrics.
    """
    curr = compute_overview(posts_current, platform_rows_current)
    prev = compute_overview(posts_previous, platform_rows_previous)

    def _delta(curr_val: float, prev_val: float) -> float:
        if prev_val == 0:
            return 100.0 if curr_val > 0 else 0.0
        return round((curr_val - prev_val) / prev_val * 100, 1)

    return {
        "posts_change":        _delta(curr["total_posts"],       prev["total_posts"]),
        "reach_change":        _delta(curr["total_reach"],       prev["total_reach"]),
        "impressions_change":  _delta(curr["total_impressions"], prev["total_impressions"]),
        "engagement_change":   _delta(curr["total_engagements"], prev["total_engagements"]),
        "success_rate_change": _delta(curr["success_rate"],      prev["success_rate"]),
    }


# ─────────────────────────────────────────────
# ADMIN / GLOBAL (used by admin analytics endpoint)
# ─────────────────────────────────────────────

def get_global_stats(db: Session, days: int = 30) -> Dict[str, Any]:
    """Platform-wide stats for admin dashboard."""
    start = _utc_now() - timedelta(days=days)

    total_users = db.query(func.count(User.id)).scalar() or 0
    new_users   = (
        db.query(func.count(User.id))
        .filter(User.created_at >= start)
        .scalar() or 0
    )
    total_posts = (
        db.query(func.count(Post.id))
        .filter(Post.created_at >= start)
        .scalar() or 0
    )
    published = (
        db.query(func.count(Post.id))
        .filter(Post.created_at >= start, Post.overall_status == "published")
        .scalar() or 0
    )
    failed = (
        db.query(func.count(Post.id))
        .filter(Post.created_at >= start, Post.overall_status == "failed")
        .scalar() or 0
    )

    # Posts per platform
    platform_counts = (
        db.query(Platform.platform, func.count(Platform.id))
        .join(Post)
        .filter(Post.created_at >= start)
        .group_by(Platform.platform)
        .all()
    )

    # Active users (posted at least once in window)
    active_users = (
        db.query(func.count(func.distinct(Post.user_id)))
        .filter(Post.created_at >= start)
        .scalar() or 0
    )

    return {
        "period_days":     days,
        "total_users":     total_users,
        "new_users":       new_users,
        "active_users":    active_users,
        "total_posts":     total_posts,
        "published":       published,
        "failed":          failed,
        "success_rate":    _safe_pct(published, total_posts),
        "platform_counts": {row[0]: row[1] for row in platform_counts},
    }


# ─────────────────────────────────────────────
# EXPORT UTILITIES
# ─────────────────────────────────────────────

def export_posts_to_csv(
    posts: List[Post],
    platform_rows: List[Platform],
) -> str:
    """
    Export post analytics data as a CSV string.
    Returns the CSV text for streaming or file download.
    """
    pp_map: Dict[int, List[Platform]] = defaultdict(list)
    for pp in platform_rows:
        pp_map[pp.post_id].append(pp)

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "post_id", "platform", "caption_preview", "scheduled_at",
        "status", "likes", "comments", "shares",
        "reach", "impressions", "engagement_rate", "retry_count",
    ])
    for post in posts:
        for pp in pp_map.get(post.id, []):
            eng  = (getattr(pp, "likes", 0) or 0) + \
                   (getattr(pp, "comments", 0) or 0) + \
                   (getattr(pp, "shares", 0) or 0)
            reach = getattr(pp, "reach", 0) or 0
            writer.writerow([
                post.id,
                pp.platform,
                (post.caption or "")[:80].replace("\n", " "),
                post.scheduled_at.isoformat() if post.scheduled_at else "",
                pp.status,
                getattr(pp, "likes",       0) or 0,
                getattr(pp, "comments",    0) or 0,
                getattr(pp, "shares",      0) or 0,
                reach,
                getattr(pp, "impressions", 0) or 0,
                round(eng / reach * 100, 2) if reach > 0 else 0.0,
                getattr(pp, "retry_count", 0) or 0,
            ])
    return output.getvalue()


def export_posts_to_json(
    posts: List[Post],
    platform_rows: List[Platform],
) -> str:
    """Export post analytics data as a JSON string."""
    pp_map: Dict[int, List[Platform]] = defaultdict(list)
    for pp in platform_rows:
        pp_map[pp.post_id].append(pp)

    data = []
    for post in posts:
        platforms_data = []
        for pp in pp_map.get(post.id, []):
            platforms_data.append({
                "platform":      pp.platform,
                "status":        pp.status,
                "likes":         getattr(pp, "likes",       0) or 0,
                "comments":      getattr(pp, "comments",    0) or 0,
                "shares":        getattr(pp, "shares",      0) or 0,
                "reach":         getattr(pp, "reach",       0) or 0,
                "impressions":   getattr(pp, "impressions", 0) or 0,
                "retry_count":   getattr(pp, "retry_count", 0) or 0,
                "platform_post_id": pp.platform_post_id,
                "published_at":  pp.published_at.isoformat() if pp.published_at else None,
            })
        data.append({
            "post_id":      post.id,
            "caption":      post.caption,
            "scheduled_at": post.scheduled_at.isoformat() if post.scheduled_at else None,
            "status":       post.overall_status,
            "platforms":    platforms_data,
        })
    return json.dumps(data, default=str, indent=2)


# ─────────────────────────────────────────────
# INTERNAL UTILITIES
# ─────────────────────────────────────────────

def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _safe_pct(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator * 100, 2)
