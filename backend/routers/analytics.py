# ═══════════════════════════════════════════════════════════════
# backend/routers/analytics.py — Analytics endpoints
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.dependencies import (
    PaginationParams,
    get_current_active_user,
    get_db,
    get_pagination,
    verify_internal_api_key,
)
from backend.models import Post, PostStatus, PublishLog, User
from backend.schemas import (
    AnalyticsSummaryResponse,
    DailyMetric,
    ErrorResponse,
    MessageResponse,
    PlatformEnum,
    PlatformMetrics,
    PostEngagementUpdate,
)

# FIX: prefix is set here only; main.py mounts this router at /api/v1 with NO
# extra prefix — so all routes resolve to /api/v1/analytics/...
# Previously tags=["Analytics"] appeared both here and in main.py causing
# duplicate tag entries in the OpenAPI docs.
router = APIRouter(
    prefix="/analytics",
    tags=["Analytics"],
    responses={
        401: {"model": ErrorResponse, "description": "Unauthorized"},
        403: {"model": ErrorResponse, "description": "Forbidden"},
    },
)


# ─── HELPERS ──────────────────────────────────────────────────
def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _date_range(days: int = 30):
    end   = _utc_now()
    start = end - timedelta(days=days)
    return start, end


def _safe_rate(numerator: int, denominator: int) -> float:
    if denominator == 0:
        return 0.0
    return round(numerator / denominator * 100, 2)


# ─── SUMMARY ──────────────────────────────────────────────────
@router.get("/summary", response_model=AnalyticsSummaryResponse)
def get_analytics_summary(
    days:         int     = Query(30, ge=1, le=365),
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> AnalyticsSummaryResponse:

    start, end = _date_range(days)

    posts: List[Post] = (
        db.query(Post)
        .filter(
            Post.user_id   == current_user.id,
            Post.created_at >= start,
            Post.created_at <= end,
        )
        .all()
    )

    total        = len(posts)
    published    = sum(1 for p in posts if p.status == PostStatus.PUBLISHED)
    failed       = sum(1 for p in posts if p.status == PostStatus.FAILED)
    scheduled    = sum(1 for p in posts if p.status == PostStatus.SCHEDULED)
    success_rate = _safe_rate(published, total)

    # ── Platform breakdown via PublishLog ─────────────────────
    post_ids = [p.id for p in posts]
    platform_map: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"total": 0, "published": 0, "failed": 0, "scheduled": 0, "retry_sum": 0}
    )

    if post_ids:
        logs: List[PublishLog] = (
            db.query(PublishLog)
            .filter(PublishLog.post_id.in_(post_ids))
            .all()
        )
        for log in logs:
            platform_name = log.platform.value if hasattr(log.platform, "value") else str(log.platform)
            m = platform_map[platform_name]
            m["total"] += 1
            log_status = log.status.value if hasattr(log.status, "value") else str(log.status)
            if log_status == PostStatus.PUBLISHED.value:
                m["published"] += 1
            elif log_status == PostStatus.FAILED.value:
                m["failed"] += 1
            elif log_status in (PostStatus.SCHEDULED.value, PostStatus.RETRYING.value):
                m["scheduled"] += 1

    platform_breakdown: List[PlatformMetrics] = []
    for platform_name, m in platform_map.items():
        try:
            p_enum = PlatformEnum(platform_name)
        except ValueError:
            continue
        platform_breakdown.append(
            PlatformMetrics(
                platform       = p_enum,
                total_posts    = m["total"],
                published      = m["published"],
                failed         = m["failed"],
                scheduled      = m["scheduled"],
                success_rate   = _safe_rate(m["published"], m["total"]),
                avg_retry_count = 0.0,
            )
        )

    # ── Daily metrics ─────────────────────────────────────────
    daily_map: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"scheduled": 0, "published": 0, "failed": 0}
    )
    for p in posts:
        if p.created_at:
            day = p.created_at.strftime("%Y-%m-%d")
            daily_map[day]["scheduled"] += 1
            if p.status == PostStatus.PUBLISHED:
                daily_map[day]["published"] += 1
            elif p.status == PostStatus.FAILED:
                daily_map[day]["failed"] += 1

    daily_metrics: List[DailyMetric] = [
        DailyMetric(
            date             = day,
            posts_scheduled  = v["scheduled"],
            posts_published  = v["published"],
            posts_failed     = v["failed"],
        )
        for day, v in sorted(daily_map.items())
    ]

    # ── Top hashtags ──────────────────────────────────────────
    top_hashtags: List[Dict[str, Any]] = []

    # ── Posting heatmap ───────────────────────────────────────
    heatmap: Dict[str, int] = defaultdict(int)
    for p in posts:
        hour_key = p.scheduled_at.strftime("%H:00") if p.scheduled_at else "00:00"
        heatmap[hour_key] += 1

    return AnalyticsSummaryResponse(
        user_id              = current_user.id,
        period_start         = start,
        period_end           = end,
        total_posts          = total,
        total_published      = published,
        total_failed         = failed,
        total_scheduled      = scheduled,
        overall_success_rate = success_rate,
        platform_breakdown   = platform_breakdown,
        daily_metrics        = daily_metrics,
        top_hashtags         = top_hashtags,
        posting_heatmap      = dict(heatmap),
    )


@router.get("/platforms", response_model=List[PlatformMetrics])
def get_platform_metrics(
    days:         int     = Query(30, ge=1, le=365),
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> List[PlatformMetrics]:
    summary = get_analytics_summary(days=days, db=db, current_user=current_user)
    return summary.platform_breakdown


@router.get("/daily", response_model=List[DailyMetric])
def get_daily_metrics(
    days:         int     = Query(30, ge=1, le=365),
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> List[DailyMetric]:
    summary = get_analytics_summary(days=days, db=db, current_user=current_user)
    return summary.daily_metrics


@router.get("/heatmap", response_model=Dict[str, int])
def get_posting_heatmap(
    days:         int     = Query(90, ge=1, le=365),
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> Dict[str, int]:
    summary = get_analytics_summary(days=days, db=db, current_user=current_user)
    return summary.posting_heatmap


@router.get("/top-hashtags", response_model=List[Dict[str, Any]])
def get_top_hashtags(
    days:         int     = Query(30, ge=1, le=365),
    limit:        int     = Query(10, ge=1, le=50),
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> List[Dict[str, Any]]:
    summary = get_analytics_summary(days=days, db=db, current_user=current_user)
    return summary.top_hashtags[:limit]


@router.get("/post/{post_id}")
def get_post_analytics(
    post_id:      int,
    db:           Session = Depends(get_db),
    current_user: User    = Depends(get_current_active_user),
) -> Dict[str, Any]:
    post: Optional[Post] = (
        db.query(Post)
        .filter(Post.id == post_id, Post.user_id == current_user.id)
        .first()
    )
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Post not found.")

    logs: List[PublishLog] = (
        db.query(PublishLog).filter(PublishLog.post_id == post_id).all()
    )

    platforms_data = [
        {
            "platform":         log.platform,
            "status":           log.status,
            "platform_post_id": log.platform_post_id,
            "published_at":     log.published_at,
            "error_message":    log.error_message,
            "attempt":          log.attempt,
        }
        for log in logs
    ]

    return {
        "post_id":      post.id,
        "status":       post.status,
        "scheduled_at": post.scheduled_at,
        "platforms":    platforms_data,
    }


# ─── ENGAGEMENT INGESTION (n8n webhook) ───────────────────────
@router.post(
    "/engagement",
    response_model=MessageResponse,
    dependencies=[Depends(verify_internal_api_key)],
)
def ingest_engagement(
    payload: PostEngagementUpdate,
    db:      Session = Depends(get_db),
) -> MessageResponse:
    return MessageResponse(message="Engagement metrics received.")


# ─── ADMIN OVERVIEW ───────────────────────────────────────────
@router.get("/admin/overview", tags=["Admin"])
def admin_overview(
    days: int     = Query(30, ge=1, le=365),
    db:   Session = Depends(get_db),
    _key: None    = Depends(verify_internal_api_key),
) -> Dict[str, Any]:
    start, end = _date_range(days)

    total_users = db.query(func.count(User.id)).scalar() or 0
    total_posts = (
        db.query(func.count(Post.id))
        .filter(Post.created_at >= start)
        .scalar() or 0
    )
    published = (
        db.query(func.count(Post.id))
        .filter(Post.created_at >= start, Post.status == PostStatus.PUBLISHED)
        .scalar() or 0
    )
    failed = (
        db.query(func.count(Post.id))
        .filter(Post.created_at >= start, Post.status == PostStatus.FAILED)
        .scalar() or 0
    )

    return {
        "period_days":  days,
        "total_users":  total_users,
        "total_posts":  total_posts,
        "published":    published,
        "failed":       failed,
        "success_rate": _safe_rate(published, total_posts),
    }