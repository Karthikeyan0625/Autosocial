# scheduler_service.py
from __future__ import annotations
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from apscheduler.executors.pool import ThreadPoolExecutor
from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger
from sqlalchemy.orm import Session
from backend.config import settings
from backend.database import SessionLocal
from backend.models import Post, PostStatus, SocialAccount

logger = logging.getLogger(__name__)

MAX_RETRY_ATTEMPTS  = 3
RETRY_DELAY_MINUTES = [5, 15, 60]
MISFIRE_GRACE_SECS  = 60 * 60
JOB_ID_PREFIX       = "post_"

def _build_scheduler() -> BackgroundScheduler:
    jobstores = {"default": SQLAlchemyJobStore(url=settings.DATABASE_URL, tablename="apscheduler_jobs")}
    executors = {"default": ThreadPoolExecutor(max_workers=10)}
    job_defaults = {"coalesce": True, "max_instances": 1, "misfire_grace_time": MISFIRE_GRACE_SECS}
    return BackgroundScheduler(jobstores=jobstores, executors=executors, job_defaults=job_defaults, timezone="UTC")

_scheduler: Optional[BackgroundScheduler] = None

def get_scheduler() -> BackgroundScheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = _build_scheduler()
    return _scheduler

def start_scheduler() -> None:
    sched = get_scheduler()
    if not sched.running:
        sched.start()
        logger.info("APScheduler started.")

def shutdown_scheduler(wait: bool = False) -> None:
    sched = get_scheduler()
    if sched.running:
        sched.shutdown(wait=wait)
        logger.info("APScheduler shut down.")

def _execute_post_job(post_id: int) -> None:
    db: Session = SessionLocal()
    try:
        post: Optional[Post] = db.query(Post).filter(Post.id == post_id).first()
        if post is None:
            logger.warning("Scheduler: post %d not found - skipping.", post_id)
            return
        if post.status == PostStatus.PUBLISHED:
            logger.info("Scheduler: post %d already published - skipping.", post_id)
            return

        platform_list = post.platforms or []
        success_platforms = []
        failed_platforms = []

        for platform_name in platform_list:
            try:
                account = (
                    db.query(SocialAccount)
                    .filter(
                        SocialAccount.user_id == post.user_id,
                        SocialAccount.platform == platform_name,
                        SocialAccount.is_active == True,
                    )
                    .first()
                )
                if not account:
                    logger.warning("No active SocialAccount for user %d platform %s", post.user_id, platform_name)
                    failed_platforms.append(platform_name)
                    continue
                _publish_single_platform_direct(platform_name, account, post, db)
                success_platforms.append(platform_name)
            except Exception as exc:
                logger.error("Failed to publish post %d on %s: %s", post_id, platform_name, exc, exc_info=True)
                failed_platforms.append(platform_name)

        if success_platforms:
            post.status = PostStatus.PUBLISHED
        else:
            post.status = PostStatus.FAILED
        db.commit()
        _send_completion_notification(post, db)
    finally:
        db.close()

def _publish_single_platform_direct(platform_name: str, account, post: Post, db: Session) -> None:
    from backend.services.social_publishers import get_publisher
    from backend.models import PostCaption, PostHashtag

    caption_row = (
        db.query(PostCaption)
        .filter(PostCaption.post_id == post.id, PostCaption.platform == platform_name)
        .first()
    )
    caption = caption_row.caption if caption_row else ""
    hashtag_rows = db.query(PostHashtag).filter(PostHashtag.post_id == post.id).all()
    hashtags = [h.tag for h in hashtag_rows]

    publisher = get_publisher(platform_name)
    result = publisher.publish(image_url=post.image_url, caption=caption, hashtags=hashtags, social_account_id=account.id)
    logger.info("Post %d published on %s (result=%s).", post.id, platform_name, result)

def _send_completion_notification(post: Post, db: Session) -> None:
    if not post.sms_on_success:
        return
    try:
        from backend.notification_service import send_sms
        user = post.user
        msg = f"[AutoSocial AI] Your post #{post.id} status: {post.status.upper()}. Check your dashboard."
        send_sms(to=user.mobile, message=msg)
    except Exception as exc:
        logger.warning("Failed to send SMS for post %d: %s", post.id, exc)

def schedule_post(post_id: int, run_at: datetime) -> str:
    sched = get_scheduler()
    job_id = f"{JOB_ID_PREFIX}{post_id}"
    _remove_job_if_exists(job_id)
    sched.add_job(func=_execute_post_job, trigger=DateTrigger(run_date=run_at, timezone="UTC"),
                  args=[post_id], id=job_id, name=f"Publish post {post_id}", replace_existing=True)
    logger.info("Scheduled post %d at %s (job_id=%s).", post_id, run_at.isoformat(), job_id)
    return job_id

def reschedule_post(post_id: int, new_run_at: datetime) -> bool:
    sched = get_scheduler()
    job_id = f"{JOB_ID_PREFIX}{post_id}"
    job = sched.get_job(job_id)
    if job is None:
        return False
    sched.reschedule_job(job_id, trigger=DateTrigger(run_date=new_run_at, timezone="UTC"))
    return True

def cancel_post(post_id: int) -> bool:
    job_id = f"{JOB_ID_PREFIX}{post_id}"
    return _remove_job_if_exists(job_id)

def get_job_info(post_id: int) -> Optional[dict]:
    sched = get_scheduler()
    job_id = f"{JOB_ID_PREFIX}{post_id}"
    job = sched.get_job(job_id)
    if job is None:
        return None
    return {"job_id": job.id, "post_id": post_id,
            "next_run_time": job.trigger.run_date if hasattr(job.trigger, "run_date") else None,
            "status": "scheduled"}

def list_pending_jobs() -> List[dict]:
    sched = get_scheduler()
    return [{"job_id": job.id, "name": job.name,
             "next_run_time": job.trigger.run_date if hasattr(job.trigger, "run_date") else None,
             "status": "scheduled"} for job in sched.get_jobs()]

def trigger_now(post_id: int) -> None:
    schedule_post(post_id, run_at=datetime.now(timezone.utc) + timedelta(seconds=2))

def _remove_job_if_exists(job_id: str) -> bool:
    sched = get_scheduler()
    try:
        sched.remove_job(job_id)
        return True
    except Exception:
        return False