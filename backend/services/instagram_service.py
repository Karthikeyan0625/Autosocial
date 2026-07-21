# instagram_service.py
# Location: autosocial_ai/app/services/instagram_service.py
# Instagram Graph API publisher — supports Feed, Reels, Carousel, and Stories.

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import httpx


logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────

GRAPH_BASE    = "https://graph.instagram.com/v19.0"
FB_GRAPH_BASE = "https://graph.facebook.com/v19.0"  # used for IG Business accounts via FB
POLL_MAX      = 30        # max status-check iterations
POLL_INTERVAL = 3         # seconds between polls

MEDIA_TYPE_IMAGE    = "IMAGE"
MEDIA_TYPE_REELS    = "REELS"
MEDIA_TYPE_CAROUSEL = "CAROUSEL_ALBUM"
MEDIA_TYPE_STORIES  = "STORIES"


# ─────────────────────────────────────────────
# EXCEPTIONS
# ─────────────────────────────────────────────

class InstagramPublishError(Exception):
    """Raised when an Instagram Graph API call fails."""
    def __init__(self, message: str, api_error: Optional[Dict] = None):
        super().__init__(message)
        self.api_error = api_error or {}


# ─────────────────────────────────────────────
# SERVICE CLASS
# ─────────────────────────────────────────────

class InstagramService:
    """
    Publishes content to Instagram via the Graph API.

    Requires:
      - An Instagram Business or Creator account
      - Linked Facebook Page
      - A Page Access Token (long-lived, 60 days) with
        instagram_basic, instagram_content_publish, pages_read_engagement scopes

    Usage::
        svc = InstagramService(access_token="...", ig_user_id="...")
        result = svc.publish_image(image_url="https://...", caption="Hello world")
    """

    def __init__(self, access_token: str, ig_user_id: str):
        self.access_token = access_token
        self.ig_user_id   = ig_user_id
        self._client_kwargs = {"timeout": httpx.Timeout(30.0)}

    # ──────────────────────────────────────────
    # PUBLIC API
    # ──────────────────────────────────────────

    def publish_image(
        self,
        image_url: str,
        caption:   str,
        hashtags:  Optional[List[str]] = None,
        location_id: Optional[str]    = None,
    ) -> Dict[str, Any]:
        """
        Publish a single image post to the Instagram Feed.

        Returns dict with 'post_id' on success.
        """
        full_caption = _build_caption(caption, hashtags)

        # Step 1 — Create media container
        container_id = self._create_image_container(
            image_url=image_url,
            caption=full_caption,
            location_id=location_id,
        )

        # Step 2 — Poll until FINISHED
        self._wait_for_container(container_id)

        # Step 3 — Publish container
        post_id = self._publish_container(container_id)
        logger.info("Instagram image published: post_id=%s", post_id)
        return {"post_id": post_id, "media_type": MEDIA_TYPE_IMAGE}

    def publish_carousel(
        self,
        image_urls: List[str],
        caption:    str,
        hashtags:   Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Publish a carousel (multi-image) post. Supports 2–10 images.
        """
        if not 2 <= len(image_urls) <= 10:
            raise InstagramPublishError("Carousel requires 2–10 images.")

        full_caption = _build_caption(caption, hashtags)

        # Step 1 — Create child containers (no caption on children)
        child_ids: List[str] = []
        for url in image_urls:
            cid = self._create_image_container(image_url=url, is_carousel_item=True)
            child_ids.append(cid)

        # Step 2 — Create carousel parent container
        parent_id = self._create_carousel_container(child_ids, full_caption)

        # Step 3 — Poll
        self._wait_for_container(parent_id)

        # Step 4 — Publish
        post_id = self._publish_container(parent_id)
        logger.info("Instagram carousel published: post_id=%s", post_id)
        return {"post_id": post_id, "media_type": MEDIA_TYPE_CAROUSEL}

    def publish_reel(
        self,
        video_url: str,
        caption:   str,
        hashtags:  Optional[List[str]] = None,
        cover_url: Optional[str]       = None,
    ) -> Dict[str, Any]:
        """Publish a Reel (short video) to Instagram."""
        full_caption = _build_caption(caption, hashtags)
        container_id = self._create_reel_container(video_url, full_caption, cover_url)
        self._wait_for_container(container_id)
        post_id = self._publish_container(container_id)
        logger.info("Instagram Reel published: post_id=%s", post_id)
        return {"post_id": post_id, "media_type": MEDIA_TYPE_REELS}

    def get_post_insights(self, post_id: str) -> Dict[str, Any]:
        """
        Fetch basic engagement metrics for a published post.
        Requires instagram_manage_insights permission.
        """
        metrics = "impressions,reach,likes,comments,shares,saved"
        url = f"{GRAPH_BASE}/{post_id}/insights"
        data = self._get(url, params={
            "metric": metrics,
            "access_token": self.access_token,
        })
        result: Dict[str, int] = {}
        for item in data.get("data", []):
            result[item["name"]] = item.get("values", [{}])[0].get("value", 0)
        return result

    def get_media_list(self, limit: int = 20) -> List[Dict[str, Any]]:
        """List recent media for this IG user."""
        url = f"{GRAPH_BASE}/{self.ig_user_id}/media"
        data = self._get(url, params={
            "fields": "id,caption,media_type,media_url,timestamp,like_count,comments_count",
            "limit":  limit,
            "access_token": self.access_token,
        })
        return data.get("data", [])

    def delete_post(self, post_id: str) -> bool:
        """Delete a published post. Returns True on success."""
        url = f"{GRAPH_BASE}/{post_id}"
        try:
            with httpx.Client(**self._client_kwargs) as client:
                resp = client.delete(url, params={"access_token": self.access_token})
                resp.raise_for_status()
            return True
        except Exception as exc:
            logger.error("Failed to delete Instagram post %s: %s", post_id, exc)
            return False

    # ──────────────────────────────────────────
    # INTERNAL — CONTAINER STEPS
    # ──────────────────────────────────────────

    def _create_image_container(
        self,
        image_url: str,
        caption: Optional[str] = None,
        location_id: Optional[str] = None,
        is_carousel_item: bool = False,
    ) -> str:
        url = f"{GRAPH_BASE}/{self.ig_user_id}/media"
        payload: Dict[str, Any] = {
            "image_url":    image_url,
            "access_token": self.access_token,
        }
        if is_carousel_item:
            payload["is_carousel_item"] = "true"
        else:
            if caption:
                payload["caption"] = caption
            if location_id:
                payload["location_id"] = location_id

        data = self._post(url, payload)
        container_id = data.get("id")
        if not container_id:
            raise InstagramPublishError("No container ID returned from media creation.", data)
        return container_id

    def _create_carousel_container(self, child_ids: List[str], caption: str) -> str:
        url = f"{GRAPH_BASE}/{self.ig_user_id}/media"
        payload = {
            "media_type":   MEDIA_TYPE_CAROUSEL,
            "children":     ",".join(child_ids),
            "caption":      caption,
            "access_token": self.access_token,
        }
        data = self._post(url, payload)
        container_id = data.get("id")
        if not container_id:
            raise InstagramPublishError("No carousel container ID returned.", data)
        return container_id

    def _create_reel_container(
        self, video_url: str, caption: str, cover_url: Optional[str]
    ) -> str:
        url = f"{GRAPH_BASE}/{self.ig_user_id}/media"
        payload: Dict[str, Any] = {
            "media_type":   MEDIA_TYPE_REELS,
            "video_url":    video_url,
            "caption":      caption,
            "access_token": self.access_token,
        }
        if cover_url:
            payload["cover_url"] = cover_url
        data = self._post(url, payload)
        container_id = data.get("id")
        if not container_id:
            raise InstagramPublishError("No Reel container ID returned.", data)
        return container_id

    def _wait_for_container(self, container_id: str) -> None:
        """Poll the container status until FINISHED or error."""
        url = f"{GRAPH_BASE}/{container_id}"
        for attempt in range(POLL_MAX):
            data = self._get(url, params={
                "fields":       "status_code,status",
                "access_token": self.access_token,
            })
            status_code = data.get("status_code", "")
            if status_code == "FINISHED":
                return
            if status_code in ("ERROR", "EXPIRED"):
                raise InstagramPublishError(
                    f"Container {container_id} status: {status_code}. Detail: {data.get('status')}",
                    data,
                )
            logger.debug(
                "Container %s status=%s (attempt %d/%d) — waiting…",
                container_id, status_code, attempt + 1, POLL_MAX,
            )
            time.sleep(POLL_INTERVAL)

        raise InstagramPublishError(
            f"Container {container_id} did not reach FINISHED within {POLL_MAX * POLL_INTERVAL}s."
        )

    def _publish_container(self, container_id: str) -> str:
        url = f"{GRAPH_BASE}/{self.ig_user_id}/media_publish"
        payload = {
            "creation_id":  container_id,
            "access_token": self.access_token,
        }
        data = self._post(url, payload)
        post_id = data.get("id")
        if not post_id:
            raise InstagramPublishError("No post ID returned from media_publish.", data)
        return post_id

    # ──────────────────────────────────────────
    # HTTP HELPERS
    # ──────────────────────────────────────────

    def _post(self, url: str, data: Dict[str, Any]) -> Dict[str, Any]:
        try:
            with httpx.Client(**self._client_kwargs) as client:
                resp = client.post(url, data=data)
            return _handle_response(resp)
        except httpx.HTTPError as exc:
            raise InstagramPublishError(f"HTTP error on POST {url}: {exc}") from exc

    def _get(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        try:
            with httpx.Client(**self._client_kwargs) as client:
                resp = client.get(url, params=params)
            return _handle_response(resp)
        except httpx.HTTPError as exc:
            raise InstagramPublishError(f"HTTP error on GET {url}: {exc}") from exc


# ─────────────────────────────────────────────
# MODULE-LEVEL HELPERS
# ─────────────────────────────────────────────

def _handle_response(resp: httpx.Response) -> Dict[str, Any]:
    """Parse response, surfacing Graph API errors as InstagramPublishError."""
    try:
        body = resp.json()
    except Exception:
        resp.raise_for_status()
        return {}

    if "error" in body:
        err = body["error"]
        msg = f"Instagram API error {err.get('code')}: {err.get('message')}"
        raise InstagramPublishError(msg, err)

    if not resp.is_success:
        raise InstagramPublishError(f"HTTP {resp.status_code}: {resp.text}", body)

    return body


def _build_caption(caption: str, hashtags: Optional[List[str]]) -> str:
    """Combine caption and hashtag list into a single Instagram caption string."""
    if not hashtags:
        return caption
    tag_string = " ".join(f"#{t.lstrip('#')}" for t in hashtags if t.strip())
    return f"{caption}\n\n{tag_string}" if tag_string else caption


# ─────────────────────────────────────────────
# FACTORY — used by scheduler_service
# ─────────────────────────────────────────────

def build_instagram_service(social_account) -> InstagramService:
    """
    Construct InstagramService from a SocialAccount ORM row.
    The SocialAccount must have `access_token` and `platform_user_id` fields.
    """
    ig_user_id = getattr(social_account, "platform_user_id", None)
    if not ig_user_id:
        raise InstagramPublishError(
            "SocialAccount is missing 'platform_user_id' (Instagram Business account ID)."
        )
    return InstagramService(
        access_token=social_account.access_token,
        ig_user_id=ig_user_id,
    )
