# facebook_service.py
# Location: autosocial_ai/app/services/facebook_service.py
# Facebook Graph API publisher — supports Page posts, photo posts, link posts, and Reels.

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.facebook.com/v19.0"


# ─────────────────────────────────────────────
# EXCEPTIONS
# ─────────────────────────────────────────────

class FacebookPublishError(Exception):
    """Raised when a Facebook Graph API call fails."""
    def __init__(self, message: str, api_error: Optional[Dict] = None):
        super().__init__(message)
        self.api_error = api_error or {}


# ─────────────────────────────────────────────
# SERVICE CLASS
# ─────────────────────────────────────────────

class FacebookService:
    """
    Publishes content to a Facebook Page via the Graph API.

    Requires:
      - A Page Access Token with scopes:
        pages_manage_posts, pages_read_engagement, publish_to_groups (optional)
      - The target Facebook Page ID

    Usage::
        svc = FacebookService(access_token="...", page_id="...")
        result = svc.publish_photo(image_url="https://...", message="Hello world")
    """

    def __init__(self, access_token: str, page_id: str):
        self.access_token = access_token
        self.page_id      = page_id
        self._timeout     = httpx.Timeout(30.0)

    # ──────────────────────────────────────────
    # PHOTO / IMAGE POST
    # ──────────────────────────────────────────

    def publish_photo(
        self,
        image_url:   str,
        message:     str,
        hashtags:    Optional[List[str]] = None,
        published:   bool = True,
        scheduled_at: Optional[int] = None,   # Unix timestamp (future)
    ) -> Dict[str, Any]:
        """
        Publish a single photo to the Facebook Page feed.

        Parameters
        ----------
        image_url    : Public HTTPS URL of the image.
        message      : Post text / caption.
        hashtags     : Optional list of hashtag strings (without #).
        published    : If False, saves as draft.
        scheduled_at : Unix timestamp for scheduled publishing (requires published=False).

        Returns
        -------
        {"post_id": "...", "media_type": "PHOTO"}
        """
        full_message = _build_message(message, hashtags)
        url = f"{GRAPH_BASE}/{self.page_id}/photos"

        payload: Dict[str, Any] = {
            "url":          image_url,
            "message":      full_message,
            "published":    str(published).lower(),
            "access_token": self.access_token,
        }
        if scheduled_at and not published:
            payload["scheduled_publish_time"] = scheduled_at

        data = self._post(url, payload)
        post_id = data.get("post_id") or data.get("id")
        if not post_id:
            raise FacebookPublishError("No post_id returned from photo publish.", data)

        logger.info("Facebook photo published: post_id=%s", post_id)
        return {"post_id": post_id, "media_type": "PHOTO"}

    # ──────────────────────────────────────────
    # MULTI-PHOTO (Carousel-style batch upload)
    # ──────────────────────────────────────────

    def publish_multi_photo(
        self,
        image_urls: List[str],
        message:    str,
        hashtags:   Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Upload multiple photos and attach them to a single feed post.
        Facebook bundles them as an album-style post.
        """
        if not 2 <= len(image_urls) <= 10:
            raise FacebookPublishError("Multi-photo post requires 2–10 images.")

        # Upload each photo as unpublished (attached_media flow)
        media_ids: List[str] = []
        for url in image_urls:
            resp = self._post(f"{GRAPH_BASE}/{self.page_id}/photos", {
                "url":          url,
                "published":    "false",
                "access_token": self.access_token,
            })
            photo_id = resp.get("id")
            if not photo_id:
                raise FacebookPublishError(f"Failed to upload photo: {url}", resp)
            media_ids.append(photo_id)

        # Publish the feed post linking all photos
        full_message = _build_message(message, hashtags)
        attached = [{"media_fbid": mid} for mid in media_ids]
        data = self._post(f"{GRAPH_BASE}/{self.page_id}/feed", {
            "message":        full_message,
            "attached_media": str(attached).replace("'", '"'),   # JSON array as string
            "access_token":   self.access_token,
        })
        post_id = data.get("id")
        if not post_id:
            raise FacebookPublishError("No post_id returned from multi-photo publish.", data)

        logger.info("Facebook multi-photo post published: post_id=%s", post_id)
        return {"post_id": post_id, "media_type": "MULTI_PHOTO", "photo_count": len(image_urls)}

    # ──────────────────────────────────────────
    # TEXT ONLY / LINK POST
    # ──────────────────────────────────────────

    def publish_text(
        self,
        message:  str,
        link_url: Optional[str] = None,
        hashtags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Publish a plain text (or link) post to the Page feed."""
        full_message = _build_message(message, hashtags)
        payload: Dict[str, Any] = {
            "message":      full_message,
            "access_token": self.access_token,
        }
        if link_url:
            payload["link"] = link_url

        data = self._post(f"{GRAPH_BASE}/{self.page_id}/feed", payload)
        post_id = data.get("id")
        if not post_id:
            raise FacebookPublishError("No post_id returned from text publish.", data)

        logger.info("Facebook text post published: post_id=%s", post_id)
        return {"post_id": post_id, "media_type": "TEXT"}

    # ──────────────────────────────────────────
    # VIDEO / REEL
    # ──────────────────────────────────────────

    def publish_video(
        self,
        video_url:   str,
        description: str,
        title:       Optional[str] = None,
        hashtags:    Optional[List[str]] = None,
        as_reel:     bool = False,
    ) -> Dict[str, Any]:
        """
        Publish a video to the Facebook Page.
        Set as_reel=True to publish as a Facebook Reel.
        """
        full_description = _build_message(description, hashtags)
        endpoint = "video_reels" if as_reel else "videos"
        url = f"{GRAPH_BASE}/{self.page_id}/{endpoint}"

        payload: Dict[str, Any] = {
            "file_url":     video_url,
            "description":  full_description,
            "access_token": self.access_token,
        }
        if title:
            payload["title"] = title
        if as_reel:
            payload["upload_phase"] = "finish"

        data = self._post(url, payload)
        post_id = data.get("id")
        if not post_id:
            raise FacebookPublishError("No post_id returned from video publish.", data)

        media_type = "REEL" if as_reel else "VIDEO"
        logger.info("Facebook %s published: post_id=%s", media_type, post_id)
        return {"post_id": post_id, "media_type": media_type}

    # ──────────────────────────────────────────
    # STORY
    # ──────────────────────────────────────────

    def publish_story(self, image_url: str) -> Dict[str, Any]:
        """Publish a photo Story to the Facebook Page."""
        data = self._post(f"{GRAPH_BASE}/{self.page_id}/photo_stories", {
            "url":          image_url,
            "access_token": self.access_token,
        })
        post_id = data.get("post_id") or data.get("id")
        if not post_id:
            raise FacebookPublishError("No post_id returned from story publish.", data)
        logger.info("Facebook Story published: post_id=%s", post_id)
        return {"post_id": post_id, "media_type": "STORY"}

    # ──────────────────────────────────────────
    # INSIGHTS
    # ──────────────────────────────────────────

    def get_post_insights(self, post_id: str) -> Dict[str, Any]:
        """
        Fetch engagement metrics for a post.
        Requires pages_read_engagement scope.
        """
        metrics = "post_impressions,post_reach,post_reactions_by_type_total,post_clicks"
        url = f"{GRAPH_BASE}/{post_id}/insights"
        try:
            data = self._get(url, params={
                "metric":       metrics,
                "access_token": self.access_token,
            })
            result: Dict[str, Any] = {}
            for item in data.get("data", []):
                values = item.get("values", [{}])
                result[item["name"]] = values[0].get("value", 0) if values else 0
            return result
        except FacebookPublishError as exc:
            logger.warning("Could not fetch insights for %s: %s", post_id, exc)
            return {}

    def get_page_insights(
        self,
        metric: str = "page_impressions,page_reach,page_fans",
        period: str = "day",
        since: Optional[int] = None,
        until: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch time-series page-level insights."""
        url = f"{GRAPH_BASE}/{self.page_id}/insights"
        params: Dict[str, Any] = {
            "metric":       metric,
            "period":       period,
            "access_token": self.access_token,
        }
        if since:
            params["since"] = since
        if until:
            params["until"] = until
        data = self._get(url, params)
        return data.get("data", [])

    # ──────────────────────────────────────────
    # PAGE INFO
    # ──────────────────────────────────────────

    def get_page_info(self) -> Dict[str, Any]:
        """Fetch basic info about the Page."""
        return self._get(f"{GRAPH_BASE}/{self.page_id}", params={
            "fields":       "id,name,fan_count,picture,link",
            "access_token": self.access_token,
        })

    def get_page_access_token(self, user_access_token: str) -> str:
        """
        Exchange a User Access Token for a long-lived Page Access Token.
        Useful when setting up a new Page connection.
        """
        data = self._get(f"{GRAPH_BASE}/{self.page_id}", params={
            "fields":       "access_token",
            "access_token": user_access_token,
        })
        page_token = data.get("access_token")
        if not page_token:
            raise FacebookPublishError("Could not retrieve Page access token.")
        return page_token

    # ──────────────────────────────────────────
    # DELETE
    # ──────────────────────────────────────────

    def delete_post(self, post_id: str) -> bool:
        """Delete a published post. Returns True on success."""
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.delete(
                    f"{GRAPH_BASE}/{post_id}",
                    params={"access_token": self.access_token},
                )
                resp.raise_for_status()
            logger.info("Facebook post %s deleted.", post_id)
            return True
        except Exception as exc:
            logger.error("Failed to delete Facebook post %s: %s", post_id, exc)
            return False

    # ──────────────────────────────────────────
    # HTTP HELPERS
    # ──────────────────────────────────────────

    def _post(self, url: str, data: Dict[str, Any]) -> Dict[str, Any]:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(url, data=data)
            return _handle_response(resp)
        except httpx.HTTPError as exc:
            raise FacebookPublishError(f"HTTP error on POST {url}: {exc}") from exc

    def _get(self, url: str, params: Dict[str, Any]) -> Dict[str, Any]:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(url, params=params)
            return _handle_response(resp)
        except httpx.HTTPError as exc:
            raise FacebookPublishError(f"HTTP error on GET {url}: {exc}") from exc


# ─────────────────────────────────────────────
# MODULE-LEVEL HELPERS
# ─────────────────────────────────────────────

def _handle_response(resp: httpx.Response) -> Dict[str, Any]:
    try:
        body = resp.json()
    except Exception:
        resp.raise_for_status()
        return {}

    if "error" in body:
        err = body["error"]
        code    = err.get("code")
        subcode = err.get("error_subcode")
        msg     = err.get("message", "Unknown error")
        raise FacebookPublishError(
            f"Facebook API error {code}/{subcode}: {msg}", err
        )

    if not resp.is_success:
        raise FacebookPublishError(f"HTTP {resp.status_code}: {resp.text}", body)

    return body


def _build_message(message: str, hashtags: Optional[List[str]]) -> str:
    if not hashtags:
        return message
    tag_string = " ".join(f"#{t.lstrip('#')}" for t in hashtags if t.strip())
    return f"{message}\n\n{tag_string}" if tag_string else message


# ─────────────────────────────────────────────
# FACTORY — used by scheduler_service
# ─────────────────────────────────────────────

def build_facebook_service(social_account) -> FacebookService:
    """Construct FacebookService from a SocialAccount ORM row."""
    page_id = getattr(social_account, "platform_user_id", None)
    if not page_id:
        raise FacebookPublishError(
            "SocialAccount is missing 'platform_user_id' (Facebook Page ID)."
        )
    return FacebookService(
        access_token=social_account.access_token,
        page_id=page_id,
    )
