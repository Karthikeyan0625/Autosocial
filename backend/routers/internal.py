# ═══════════════════════════════════════════════════════════════
# backend/routers/internal.py — Internal endpoints for n8n workflows
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.dependencies import get_db
from backend.models import User, Notification, Post, PostStatus
from backend.config import settings

router = APIRouter()


def _verify_internal(x_n8n_secret: str = Header(..., alias="X-N8N-Secret")):
    if x_n8n_secret != settings.INTERNAL_API_KEY:
        raise HTTPException(status_code=403, detail="Forbidden")


# ─── Notification Prefs ───────────────────────────────────────
@router.get("/users/{user_id}/notification-prefs")
def get_notification_prefs(
    user_id: int,
    db: Session = Depends(get_db),
    _: None = Depends(_verify_internal),
):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return {
            "sms_enabled":      True,
            "email_enabled":    False,
            "telegram_enabled": False,
            "whatsapp_enabled": False,
            "phone":            "",
            "email":            "",
        }
    return {
        "sms_enabled":      user.sms_enabled if user.sms_enabled is not None else True,
        "email_enabled":    False,
        "telegram_enabled": False,
        "whatsapp_enabled": False,
        "phone":            user.phone or "",
        "email":            user.email or "",
    }


# ─── Notification Log ─────────────────────────────────────────
class NotificationLogRequest(BaseModel):
    user_id:       int
    post_id:       Optional[int] = None
    event:         str
    channels_sent: Optional[Dict[str, Any]] = None
    status:        str = "sent"


@router.post("/notification-log")
def log_notification(
    data: NotificationLogRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_verify_internal),
):
    notif = Notification(
        user_id = data.user_id,
        type    = data.event,
        message = f"Notification sent via {data.channels_sent or {}} — status: {data.status}",
    )
    db.add(notif)
    db.commit()
    return {"success": True}


# ─── Workflow Error Log ───────────────────────────────────────
class WorkflowErrorRequest(BaseModel):
    workflow_name:  str
    execution_id:   Optional[str] = None
    post_id:        Optional[int] = None
    user_id:        Optional[int] = None
    error_message:  str
    attempt:        int = 1
    is_transient:   bool = False
    is_auth_error:  bool = False
    should_retry:   bool = False
    backoff_seconds: int = 0


@router.post("/workflow-error")
def log_workflow_error(
    data: WorkflowErrorRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_verify_internal),
):
    if data.user_id:
        notif = Notification(
            user_id = data.user_id,
            type    = "workflow_error",
            message = f"Workflow '{data.workflow_name}' failed: {data.error_message[:200]}",
        )
        db.add(notif)
        db.commit()
    return {"success": True}


# ─── Post Status Update ───────────────────────────────────────
class PostStatusRequest(BaseModel):
    status:        str
    note:          Optional[str] = None
    error_message: Optional[str] = None
    final_failure: Optional[bool] = False


@router.patch("/posts/{post_id}/status")
def update_post_status(
    post_id: int,
    data: PostStatusRequest,
    db: Session = Depends(get_db),
    _: None = Depends(_verify_internal),
):
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    try:
        post.status = PostStatus(data.status)
    except ValueError:
        pass
    db.commit()
    return {"success": True, "post_id": post_id, "status": data.status}

# ─── Trigger Post Now (internal) ─────────────────────────────
@router.post("/trigger-post/{post_id}")
def trigger_post_now(post_id: int):
    from backend.services.scheduler_service import trigger_now
    trigger_now(post_id=post_id)
    return {"message": f"Post {post_id} triggered"}