# ═══════════════════════════════════════════════════════════════
# backend/routers/posts.py — Post CRUD + Scheduling
# ═══════════════════════════════════════════════════════════════

import json
import os
import shutil
import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.config import settings
from backend.dependencies import get_current_active_user, get_db   # FIX: import from dependencies
from backend.models import Language, Platform, Post, PostCaption, PostHashtag, PostStatus, PublishLog
from backend.services.ai_service import (                           # must exist — see ai_service.py stub
    analyze_image,
    generate_captions,
    generate_hashtags,
    moderate_content,
)
from backend.services.notification_service import n8n_service, sms_service
from backend.services.cloudinary_service import upload_image as cloudinary_upload  # must exist — see stub

router = APIRouter()


# ─── Schemas ──────────────────────────────────────────────────
class PostCallbackPayload(BaseModel):
    platform:         str
    status:           str
    platform_post_id: Optional[str] = None
    error_message:    Optional[str] = None
    attempt:          int = 1


class PostResponse(BaseModel):
    id:           int
    status:       str
    platforms:    list
    scheduled_at: Optional[datetime] = None
    image_url:    Optional[str] = None
    created_at:   datetime

    model_config = {"from_attributes": True}


# ─── Create Post ──────────────────────────────────────────────
@router.post("/create", status_code=201)
async def create_post(
    background_tasks: BackgroundTasks,
    image:            UploadFile = File(...),
    platforms:        str        = Form(...),
    language:         str        = Form("en"),
    scheduled_at:     Optional[str]  = Form(None),
    publish_now:      bool            = Form(False),
    mobile_number:    Optional[str]  = Form(None),
    sms_on_success:   bool            = Form(True),
    custom_notes:     Optional[str]  = Form(None),
    db:               Session         = Depends(get_db),
    current_user                      = Depends(get_current_active_user),
):
    # 1. Save uploaded image
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    ext      = image.filename.rsplit(".", 1)[-1] if image.filename and "." in image.filename else "jpg"
    filename = f"{uuid.uuid4()}.{ext}"
    filepath = os.path.join(settings.UPLOAD_DIR, filename)
    with open(filepath, "wb") as f:
        shutil.copyfileobj(image.file, f)

    platform_list = json.loads(platforms)

    # 1b. Upload to Cloudinary for public URL
    try:
        public_image_url = await cloudinary_upload(filepath)
    except Exception as e:
        public_image_url = None
        print(f'Cloudinary upload failed: {e}')

    import asyncio

    # 2. AI Image Analysis
    analysis = await analyze_image(filepath)
    await asyncio.sleep(4)   # wait 4s between Gemini calls — avoid RPM limit

    # 3. AI Content Moderation
    moderation = await moderate_content("", analysis)
    if not moderation.get("passed", True):
        os.remove(filepath)
        raise HTTPException(
            status_code=422,
            detail={
                "message":         "Content failed moderation",
                "flags":           moderation.get("flags", []),
                "recommendations": moderation.get("recommendations", []),
            },
        )
    await asyncio.sleep(4)

    # 4. Generate captions
    captions = await generate_captions(
        image_analysis = analysis,
        platforms      = platform_list,
        language       = language,
        brand_tone     = current_user.brand_tone or "professional",
        custom_notes   = custom_notes,
    )
    await asyncio.sleep(4)

    # 5. Generate hashtags
    hashtags_data = await generate_hashtags(analysis, platform_list, language)

    # 6. Parse schedule time
    sched_dt = None

    if scheduled_at:
        sched_dt = datetime.fromisoformat(scheduled_at).replace(tzinfo=__import__('datetime').timezone.utc)

    # 7. Create Post record

    post = Post(
        user_id           = current_user.id,
        image_local_path  = filepath,
        image_url         = public_image_url or f"/static/uploads/{filename}",
        ai_image_analysis = json.dumps(analysis),
        platforms         = platform_list,
        language          = language,
        scheduled_at      = sched_dt,
        publish_now       = publish_now,
        mobile_number     = mobile_number or current_user.phone,
        sms_on_success    = sms_on_success,
        moderation_passed = moderation.get("passed"),
        status            = PostStatus.SCHEDULED if sched_dt else PostStatus.PENDING,
    )
    db.add(post)
    db.flush()

    # 8. Save captions
    for platform_name, caption_text in captions.items():
        # FIX: coerce platform_name string to Platform enum so the Enum(Platform)
        # column constraint is satisfied and no DB write error is raised
        try:
            platform_enum = Platform(platform_name)
        except ValueError:
            continue  # skip unknown platform names gracefully
        db.add(PostCaption(
            post_id    = post.id,
            platform   = platform_enum,
            language   = language,
            caption    = caption_text,
            char_count = len(caption_text),
        ))

    # 9. Save hashtags
    for tag in hashtags_data.get("universal", []):
        db.add(PostHashtag(post_id=post.id, tag=tag))

    for platform_name, tags in hashtags_data.items():
        if platform_name != "universal" and isinstance(tags, list):
            try:
                platform_enum = Platform(platform_name)
            except ValueError:
                platform_enum = None
            for tag in tags:
                db.add(PostHashtag(post_id=post.id, tag=tag, platform=platform_enum))

    db.commit()
    db.refresh(post)

    # 9c. Schedule with APScheduler if scheduled_at is set
    if sched_dt and not publish_now:
        from backend.services.scheduler_service import schedule_post
        schedule_post(post_id=post.id, run_at=sched_dt)

    # 9b. Publish immediately if publish_now=True (image optional — text posts skip image platforms)
    if publish_now:
        background_tasks.add_task(
            _publish_to_platforms,
            post_id   = post.id,
            image_url = public_image_url,
            captions  = captions,
            hashtags  = hashtags_data.get("universal", []),
            platforms = platform_list,
        )

    # 10. Trigger n8n workflow in background
    # FIX: pass keyword arguments individually, not as a single dict positional arg
    background_tasks.add_task(
        _trigger_n8n_workflow,
        post_id      = post.id,
        user_id      = current_user.id,
        image_url    = post.image_url,
        platforms    = platform_list,
        captions     = captions,
        hashtags     = hashtags_data,
        scheduled_at = scheduled_at,
        publish_now  = publish_now,
        mobile_number = post.mobile_number,
    )

    # 11. Send scheduling SMS
    if post.mobile_number and sms_on_success:
        schedule_str = sched_dt.strftime("%b %d at %I:%M %p") if sched_dt else "immediately"
        background_tasks.add_task(
            sms_service.send_post_scheduled,
            post.mobile_number,
            platform_list,
            schedule_str,
        )

    return {
        "post_id":     post.id,
        "status":      post.status,
        "platforms":   platform_list,
        "captions":    captions,
        "hashtags":    hashtags_data,
        "ai_analysis": analysis,
        "scheduled_at": scheduled_at,
        "message":     "Post created and queued successfully",
    }


async def _trigger_n8n_workflow(**kwargs):
    """Background task: fire and forget n8n webhook."""
    try:
        # FIX: kwargs is now a real dict of keyword args (not a positional dict)
        await n8n_service.trigger_post_workflow(**kwargs)
    except Exception as e:
        print(f"[n8n] Workflow trigger failed: {e}")


# ─── Get Posts List ───────────────────────────────────────────
@router.get("/")
async def get_posts(
    status:       Optional[str] = None,
    platform:     Optional[str] = None,
    limit:        int = 20,
    offset:       int = 0,
    db:           Session = Depends(get_db),
    current_user  = Depends(get_current_active_user),
):
    query = db.query(Post).filter(Post.user_id == current_user.id)
    if status:
        query = query.filter(Post.status == status)
    # FIX: count before applying offset/limit so total reflects all matching rows
    total = query.count()
    posts = query.order_by(Post.created_at.desc()).offset(offset).limit(limit).all()
    return {"posts": posts, "total": total, "limit": limit, "offset": offset}


# ─── Dashboard Summary — declared BEFORE /{post_id} ──────────
# FIX: specific paths must come before parameterised ones in FastAPI;
# otherwise /dashboard/summary is swallowed by /{post_id} as post_id="dashboard"
@router.get("/dashboard/summary")
async def dashboard_summary(
    db:          Session = Depends(get_db),
    current_user = Depends(get_current_active_user),
):
    uid        = current_user.id
    total      = db.query(Post).filter(Post.user_id == uid).count()
    scheduled  = db.query(Post).filter(Post.user_id == uid, Post.status == PostStatus.SCHEDULED).count()
    failed     = db.query(Post).filter(Post.user_id == uid, Post.status == PostStatus.FAILED).count()
    published  = db.query(Post).filter(Post.user_id == uid, Post.status == PostStatus.PUBLISHED).count()

    return {
        "total_posts":   total,
        "scheduled":     scheduled,
        "failed":        failed,
        "published":     published,
        "success_rate":  round((published / total * 100) if total > 0 else 0, 1),
    }


# ─── Get Single Post ──────────────────────────────────────────
@router.get("/{post_id}")
async def get_post(
    post_id:     int,
    db:          Session = Depends(get_db),
    current_user = Depends(get_current_active_user),
):
    post = db.query(Post).filter(Post.id == post_id, Post.user_id == current_user.id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    return post


# ─── Delete Post ──────────────────────────────────────────────
@router.delete("/{post_id}", status_code=204)
async def delete_post(
    post_id:     int,
    db:          Session = Depends(get_db),
    current_user = Depends(get_current_active_user),
):
    post = db.query(Post).filter(Post.id == post_id, Post.user_id == current_user.id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.status == PostStatus.PUBLISHED:
        raise HTTPException(status_code=400, detail="Cannot delete published posts")
    db.delete(post)
    db.commit()


# ─── Retry Failed Post ────────────────────────────────────────
@router.post("/{post_id}/retry")
async def retry_post(
    post_id:          int,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
    current_user       = Depends(get_current_active_user),
):
    post = db.query(Post).filter(Post.id == post_id, Post.user_id == current_user.id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    if post.status != PostStatus.FAILED:
        raise HTTPException(status_code=400, detail="Only failed posts can be retried")
    if post.retry_count >= post.max_retries:
        raise HTTPException(status_code=400, detail=f"Max retries ({post.max_retries}) reached")

    post.status      = PostStatus.RETRYING
    post.retry_count += 1
    db.commit()

    background_tasks.add_task(
        n8n_service.trigger_retry_workflow,
        post_id,
        post.platforms[0] if post.platforms else "instagram",
        post.retry_count,
    )

    return {"message": "Retry triggered", "attempt": post.retry_count}


# ─── n8n Callback Endpoint ────────────────────────────────────
@router.post("/{post_id}/callback")
async def post_callback(
    post_id:          int,
    payload:          PostCallbackPayload,
    background_tasks: BackgroundTasks,
    db:               Session = Depends(get_db),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        return {"status": "ignored", "reason": "post not found"}

    log = PublishLog(
        post_id          = post_id,
        platform         = payload.platform,
        status           = payload.status,
        platform_post_id = payload.platform_post_id,
        error_message    = payload.error_message,
        attempt          = payload.attempt,
        published_at     = datetime.utcnow() if payload.status == "published" else None,
    )
    db.add(log)

    # FIX: compare log.status using the Enum constant, not a bare string;
    # storing PostStatus enum values means == "published" is always False
    all_logs = db.query(PublishLog).filter(PublishLog.post_id == post_id).all()
    statuses = [lg.status for lg in all_logs] + [PostStatus(payload.status)]

    if all(s == PostStatus.PUBLISHED for s in statuses):
        post.status = PostStatus.PUBLISHED
    elif payload.status == PostStatus.FAILED.value and post.retry_count >= post.max_retries:
        post.status = PostStatus.FAILED

    db.commit()

    if post.mobile_number and post.sms_on_success:
        if payload.status == PostStatus.PUBLISHED.value:
            background_tasks.add_task(
                sms_service.send_post_success,
                post.mobile_number,
                payload.platform,
                f"Post #{post_id}",
            )
        elif payload.status == PostStatus.FAILED.value:
            background_tasks.add_task(
                sms_service.send_post_failed,
                post.mobile_number,
                payload.platform,
                payload.error_message or "Unknown error",
            )

    return {"status": "received", "post_id": post_id}

async def _publish_to_platforms(post_id, image_url, captions, hashtags, platforms):
    """
    Background task: publish to all selected platforms.

    Routing logic:
      - Instagram  : image required (Graph API has no text-only post support)
      - Facebook   : image required for photo posts
      - LinkedIn   : text-only OR image — uses publish_text() when no image
      - Twitter/X  : text-only supported (future)
    """
    import os
    from dotenv import load_dotenv
    from backend.database import SessionLocal
    from backend.models import Post, PostStatus

    load_dotenv()
    published_any = False
    has_image = bool(image_url)

    # ── Instagram (image mandatory) ──────────────────────────────
    if 'instagram' in platforms:
        if not has_image:
            print('[Instagram] Skipped — Instagram does not support text-only posts.')
        else:
            try:
                from backend.services.instagram_service import InstagramService
                token   = os.getenv('INSTAGRAM_ACCESS_TOKEN')
                user_id = os.getenv('INSTAGRAM_USER_ID')
                if token and user_id:
                    svc    = InstagramService(access_token=token, ig_user_id=user_id)
                    result = svc.publish_image(
                        image_url = image_url,
                        caption   = captions.get('instagram') or 'Posted via AutoSocial AI!',
                        hashtags  = hashtags or [],
                    )
                    print(f'[Instagram] Published post_id={post_id} ig_post_id={result.get("post_id")}')
                    published_any = True
                else:
                    print('[Instagram] Token/User ID not configured in .env')
            except Exception as e:
                print(f'[Instagram] Publish failed: {e}')

    # ── Facebook (image mandatory for photo posts) ────────────────
    if 'facebook' in platforms:
        if not has_image:
            print('[Facebook] Skipped — image required for Facebook photo posts.')
        else:
            try:
                from backend.services.facebook_service import FacebookService
                fb_token   = os.getenv('FACEBOOK_PAGE_ACCESS_TOKEN')
                fb_page_id = os.getenv('FACEBOOK_PAGE_ID')
                if fb_token and fb_page_id:
                    svc    = FacebookService(access_token=fb_token, page_id=fb_page_id)
                    result = svc.publish_photo(
                        image_url = image_url,
                        message   = captions.get('facebook') or 'Posted via AutoSocial AI!',
                        hashtags  = hashtags or [],
                    )
                    print(f'[Facebook] Published post_id={post_id} fb_post_id={result.get("post_id")}')
                    published_any = True
                else:
                    print('[Facebook] Token/Page ID not configured in .env')
            except Exception as e:
                print(f'[Facebook] Publish failed: {e}')

    # ── LinkedIn (text-only OR image) ────────────────────────────
    if 'linkedin' in platforms:
        try:
            from backend.services.linkedin_service import LinkedInService
            li_token = os.getenv('LINKEDIN_ACCESS_TOKEN')
            li_urn   = os.getenv('LINKEDIN_AUTHOR_URN')
            if li_token and li_urn:
                svc     = LinkedInService(access_token=li_token, author_urn=li_urn)
                caption = captions.get('linkedin') or 'Posted via AutoSocial AI!'

                if has_image:
                    # Image post
                    result = svc.publish_image(
                        image_url  = image_url,
                        commentary = caption,
                        hashtags   = hashtags or [],
                    )
                    print(f'[LinkedIn] Image post published post_id={post_id} li_post_id={result.get("post_id")}')
                else:
                    # Text-only post using publish_text()
                    result = svc.publish_text(
                        text     = caption,
                        hashtags = hashtags or [],
                    )
                    print(f'[LinkedIn] Text post published post_id={post_id} li_post_id={result.get("post_id")}')

                published_any = True
            else:
                print('[LinkedIn] Access token / Author URN not configured in .env')
        except Exception as e:
            print(f'[LinkedIn] Publish failed: {e}')

    # ── Update DB status ──────────────────────────────────────────
    db = SessionLocal()
    try:
        post = db.query(Post).filter(Post.id == post_id).first()
        if post:
            post.status = PostStatus.PUBLISHED if published_any else PostStatus.FAILED
            db.commit()
    finally:
        db.close()
