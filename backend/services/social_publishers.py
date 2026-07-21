# backend/services/social_publishers.py
# Router: maps platform name -> publisher callable

from __future__ import annotations
import os
import logging
from typing import Any, Dict
from backend.database import SessionLocal
from backend.models import SocialAccount, Platform

logger = logging.getLogger(__name__)


class PublisherError(Exception):
    pass


class InstagramPublisher:
    def publish(self, image_url: str, caption: str, hashtags: list, social_account_id: int) -> Dict[str, Any]:
        from backend.services.instagram_service import InstagramService
        db = SessionLocal()
        try:
            account = db.query(SocialAccount).filter(SocialAccount.id == social_account_id).first()
            if not account:
                raise PublisherError(f"SocialAccount {social_account_id} not found")
            ig_user_id = getattr(account, "account_id", None)
            if not ig_user_id:
                raise PublisherError("SocialAccount missing account_id (Instagram User ID)")
            svc = InstagramService(access_token=account.access_token, ig_user_id=ig_user_id)
            return svc.publish_image(image_url=image_url, caption=caption, hashtags=hashtags)
        finally:
            db.close()


class FacebookPublisher:
    def publish(self, image_url: str, caption: str, hashtags: list, social_account_id: int) -> Dict[str, Any]:
        from backend.services.facebook_service import FacebookService
        db = SessionLocal()
        try:
            account = db.query(SocialAccount).filter(SocialAccount.id == social_account_id).first()
            if not account:
                raise PublisherError(f"SocialAccount {social_account_id} not found")
            svc = FacebookService(access_token=account.access_token, page_id=account.account_id)
            return svc.publish_photo(image_url=image_url, message=caption, hashtags=hashtags)
        finally:
            db.close()


class LinkedInPublisher:
    def publish(self, image_url: str, caption: str, hashtags: list, social_account_id: int) -> Dict[str, Any]:
        from backend.services.linkedin_service import LinkedInService
        db = SessionLocal()
        try:
            account = db.query(SocialAccount).filter(SocialAccount.id == social_account_id).first()
            if not account:
                raise PublisherError(f"SocialAccount {social_account_id} not found")
            svc = LinkedInService(access_token=account.access_token, author_urn=account.account_id)
            if image_url:
                return svc.publish_image(image_url=image_url, commentary=caption, hashtags=hashtags)
            else:
                return svc.publish_text(text=caption, hashtags=hashtags)
        finally:
            db.close()


_PUBLISHERS = {
    "instagram": InstagramPublisher(),
    "facebook":  FacebookPublisher(),
    "linkedin":  LinkedInPublisher(),
}


def get_publisher(platform: str):
    pub = _PUBLISHERS.get(str(platform).lower().replace("Platform.", ""))
    if pub is None:
        raise PublisherError(f"No publisher for platform: {platform}")
    return pub