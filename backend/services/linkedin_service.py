# linkedin_service.py
# Location: autosocial_ai/app/services/linkedin_service.py
# LinkedIn REST API v2 publisher — supports text posts, image posts, articles, and documents.

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional
from enum import Enum

import httpx

logger = logging.getLogger(__name__)

API_BASE   = "https://api.linkedin.com/v2"
MEDIA_BASE = "https://api.linkedin.com/v2/assets"


# ─────────────────────────────────────────────
# ENUMS / CONSTANTS
# ─────────────────────────────────────────────

class LinkedInVisibility(str, Enum):
    PUBLIC       = "PUBLIC"
    CONNECTIONS  = "CONNECTIONS"


class LinkedInMediaCategory(str, Enum):
    NONE     = "NONE"
    IMAGE    = "IMAGE"
    VIDEO    = "VIDEO"
    DOCUMENT = "DOCUMENT"


# ─────────────────────────────────────────────
# EXCEPTIONS
# ─────────────────────────────────────────────

class LinkedInPublishError(Exception):
    def __init__(self, message: str, api_response: Optional[Dict] = None):
        super().__init__(message)
        self.api_response = api_response or {}


# ─────────────────────────────────────────────
# SERVICE CLASS
# ─────────────────────────────────────────────

class LinkedInService:
    """
    Publishes content to LinkedIn via the v2 REST API (UGC Posts endpoint).

    Requires:
      - An OAuth 2.0 access token with scopes:
        openid, profile, email, w_member_social
      - The user's LinkedIn URN (e.g. "urn:li:person:ABC123")

    For Organization pages, replace person URN with "urn:li:organization:..."

    Usage::
        svc = LinkedInService(access_token="...", author_urn="urn:li:person:ABC123")
        result = svc.publish_text("Hello LinkedIn!")
    """

    def __init__(self, access_token: str, author_urn: str):
        self.access_token = access_token
        self.author_urn   = author_urn
        self._headers = {
            "Authorization":  f"Bearer {access_token}",
            "Content-Type":   "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": "202401",
        }
        self._timeout = httpx.Timeout(30.0)

    # ──────────────────────────────────────────
    # TEXT POST
    # ──────────────────────────────────────────

    def publish_text(
        self,
        text:       str,
        hashtags:   Optional[List[str]] = None,
        visibility: LinkedInVisibility  = LinkedInVisibility.PUBLIC,
    ) -> Dict[str, Any]:
        """
        Publish a plain text post to LinkedIn.

        Returns
        -------
        {"post_id": "urn:li:share:...", "media_type": "TEXT"}
        """
        full_text = _build_text(text, hashtags)
        body = _build_ugc_body(
            author=self.author_urn,
            commentary=full_text,
            visibility=visibility,
        )
        data = self._post(f"{API_BASE}/ugcPosts", body)
        post_id = data.get("id") or _extract_header_id(data)
        logger.info("LinkedIn text post published: %s", post_id)
        return {"post_id": post_id, "media_type": "TEXT"}

    # ──────────────────────────────────────────
    # IMAGE POST
    # ──────────────────────────────────────────

    def publish_image(
        self,
        image_url:  str,
        commentary: str,
        hashtags:   Optional[List[str]] = None,
        alt_text:   Optional[str]       = None,
        title:      Optional[str]       = None,
        visibility: LinkedInVisibility  = LinkedInVisibility.PUBLIC,
    ) -> Dict[str, Any]:
        """
        Publish an image post using the LinkedIn Media API (register → upload → publish).

        Parameters
        ----------
        image_url  : Publicly accessible HTTPS URL of the image.
        commentary : Post body text.
        """
        full_text = _build_text(commentary, hashtags)

        # Step 1 — Register upload
        asset_urn, upload_url = self._register_image_upload()

        # Step 2 — Download source image and PUT to upload URL
        image_bytes = _download_bytes(image_url)
        self._upload_binary(upload_url, image_bytes, content_type="image/jpeg")

        # Step 3 — Create UGC post referencing asset
        body = _build_ugc_body(
            author=self.author_urn,
            commentary=full_text,
            visibility=visibility,
            media=[{
                "status":      "READY",
                "media":       asset_urn,
                "description": {"text": alt_text or commentary[:200]},
                "title":       {"text": title or ""},
            }],
            media_category=LinkedInMediaCategory.IMAGE,
        )

        data = self._post(f"{API_BASE}/ugcPosts", body)
        post_id = data.get("id") or _extract_header_id(data)
        logger.info("LinkedIn image post published: %s (asset=%s)", post_id, asset_urn)
        return {"post_id": post_id, "media_type": "IMAGE", "asset_urn": asset_urn}

    # ──────────────────────────────────────────
    # MULTI-IMAGE POST
    # ──────────────────────────────────────────

    def publish_multi_image(
        self,
        image_urls:  List[str],
        commentary:  str,
        hashtags:    Optional[List[str]] = None,
        visibility:  LinkedInVisibility  = LinkedInVisibility.PUBLIC,
    ) -> Dict[str, Any]:
        """Publish a post with multiple images (LinkedIn carousel-style)."""
        if not 2 <= len(image_urls) <= 9:
            raise LinkedInPublishError("Multi-image posts require 2–9 images.")

        full_text = _build_text(commentary, hashtags)
        media_list: List[Dict[str, Any]] = []

        for url in image_urls:
            asset_urn, upload_url = self._register_image_upload()
            image_bytes = _download_bytes(url)
            self._upload_binary(upload_url, image_bytes, content_type="image/jpeg")
            media_list.append({
                "status": "READY",
                "media":  asset_urn,
            })

        body = _build_ugc_body(
            author=self.author_urn,
            commentary=full_text,
            visibility=visibility,
            media=media_list,
            media_category=LinkedInMediaCategory.IMAGE,
        )
        data = self._post(f"{API_BASE}/ugcPosts", body)
        post_id = data.get("id") or _extract_header_id(data)
        logger.info("LinkedIn multi-image post published: %s", post_id)
        return {"post_id": post_id, "media_type": "MULTI_IMAGE", "image_count": len(image_urls)}

    # ──────────────────────────────────────────
    # ARTICLE / LINK POST
    # ──────────────────────────────────────────

    def publish_article(
        self,
        url:         str,
        commentary:  str,
        title:       Optional[str] = None,
        description: Optional[str] = None,
        thumbnail:   Optional[str] = None,
        hashtags:    Optional[List[str]] = None,
        visibility:  LinkedInVisibility  = LinkedInVisibility.PUBLIC,
    ) -> Dict[str, Any]:
        """Publish a link/article post."""
        full_text = _build_text(commentary, hashtags)

        media: Dict[str, Any] = {
            "status":       "READY",
            "originalUrl":  url,
        }
        if title:
            media["title"] = {"text": title}
        if description:
            media["description"] = {"text": description}
        if thumbnail:
            media["thumbnails"] = [{"resolvedUrl": thumbnail}]

        body = _build_ugc_body(
            author=self.author_urn,
            commentary=full_text,
            visibility=visibility,
            media=[media],
            media_category=LinkedInMediaCategory.NONE,
        )
        data = self._post(f"{API_BASE}/ugcPosts", body)
        post_id = data.get("id") or _extract_header_id(data)
        logger.info("LinkedIn article post published: %s", post_id)
        return {"post_id": post_id, "media_type": "ARTICLE"}

    # ──────────────────────────────────────────
    # PROFILE / NETWORK
    # ──────────────────────────────────────────

    def get_profile(self) -> Dict[str, Any]:
        """Fetch the authenticated member's profile."""
        data = self._get(f"{API_BASE}/userinfo")
        return {
            "urn":        f"urn:li:person:{data.get('sub', '')}",
            "name":       data.get("name"),
            "email":      data.get("email"),
            "avatar_url": data.get("picture"),
        }

    def get_organization_urn(self, org_id: str) -> str:
        return f"urn:li:organization:{org_id}"

    # ──────────────────────────────────────────
    # POST STATISTICS
    # ──────────────────────────────────────────

    def get_post_stats(self, post_urn: str) -> Dict[str, Any]:
        """
        Fetch social counts for a post (likes, comments, shares, impressions).
        Requires r_organization_social or w_member_social scope.
        """
        encoded_urn = post_urn.replace(":", "%3A")
        try:
            data = self._get(
                f"{API_BASE}/socialActions/{encoded_urn}",
            )
            return {
                "likes":       data.get("likesSummary", {}).get("totalLikes", 0),
                "comments":    data.get("commentsSummary", {}).get("totalFirstLevelComments", 0),
                "shares":      data.get("shareStatistics", {}).get("shareCount", 0),
                "impressions": data.get("shareStatistics", {}).get("impressionCount", 0),
                "clicks":      data.get("shareStatistics", {}).get("clickCount", 0),
                "engagement":  data.get("shareStatistics", {}).get("engagement", 0.0),
            }
        except LinkedInPublishError as exc:
            logger.warning("Could not fetch stats for %s: %s", post_urn, exc)
            return {}

    # ──────────────────────────────────────────
    # DELETE
    # ──────────────────────────────────────────

    def delete_post(self, post_urn: str) -> bool:
        """Delete a UGC post. Requires w_member_social scope."""
        encoded = post_urn.replace(":", "%3A")
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.delete(
                    f"{API_BASE}/ugcPosts/{encoded}",
                    headers=self._headers,
                )
                resp.raise_for_status()
            logger.info("LinkedIn post %s deleted.", post_urn)
            return True
        except Exception as exc:
            logger.error("Failed to delete LinkedIn post %s: %s", post_urn, exc)
            return False

    # ──────────────────────────────────────────
    # MEDIA UPLOAD HELPERS
    # ──────────────────────────────────────────

    def _register_image_upload(self) -> tuple[str, str]:
        """Register an image upload and get an asset URN + upload URL."""
        body = {
            "registerUploadRequest": {
                "owner": self.author_urn,
                "recipes": ["urn:li:digitalmediaRecipe:feedshare-image"],
                "serviceRelationships": [{
                    "identifier":       "urn:li:userGeneratedContent",
                    "relationshipType": "OWNER",
                }],
                "supportedUploadMechanism": ["SYNCHRONOUS_UPLOAD"],
            }
        }
        data = self._post(f"{API_BASE}/assets?action=registerUpload", body)
        value     = data.get("value", {})
        asset_urn = value.get("asset")
        endpoints = value.get("uploadMechanism", {}).get(
            "com.linkedin.digitalmedia.uploading.MediaUploadHttpRequest", {}
        )
        upload_url = endpoints.get("uploadUrl")
        if not asset_urn or not upload_url:
            raise LinkedInPublishError("Failed to register image upload.", data)
        return asset_urn, upload_url

    def _upload_binary(self, upload_url: str, data: bytes, content_type: str) -> None:
        """PUT binary data to LinkedIn's upload URL."""
        with httpx.Client(timeout=httpx.Timeout(60.0)) as client:
            resp = client.put(
                upload_url,
                content=data,
                headers={
                    "Authorization":  f"Bearer {self.access_token}",
                    "Content-Type":   content_type,
                },
            )
        if not resp.is_success:
            raise LinkedInPublishError(
                f"Binary upload failed: HTTP {resp.status_code}", {}
            )

    # ──────────────────────────────────────────
    # HTTP
    # ──────────────────────────────────────────

    def _post(self, url: str, body: Dict[str, Any]) -> Dict[str, Any]:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(url, json=body, headers=self._headers)
            return _handle_response(resp)
        except httpx.HTTPError as exc:
            raise LinkedInPublishError(f"HTTP error on POST {url}: {exc}") from exc

    def _get(self, url: str, params: Optional[Dict] = None) -> Dict[str, Any]:
        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.get(url, headers=self._headers, params=params or {})
            return _handle_response(resp)
        except httpx.HTTPError as exc:
            raise LinkedInPublishError(f"HTTP error on GET {url}: {exc}") from exc


# ─────────────────────────────────────────────
# MODULE-LEVEL HELPERS
# ─────────────────────────────────────────────

def _handle_response(resp: httpx.Response) -> Dict[str, Any]:
    try:
        body = resp.json()
    except Exception:
        if resp.is_success:
            return {"id": resp.headers.get("x-linkedin-id")}
        resp.raise_for_status()
        return {}

    if not resp.is_success:
        msg = body.get("message") or body.get("errorDetails") or str(body)
        raise LinkedInPublishError(
            f"LinkedIn API error {resp.status_code}: {msg}", body
        )
    return body


def _extract_header_id(data: Dict) -> Optional[str]:
    return data.get("x-linkedin-id") or data.get("id")


def _build_text(text: str, hashtags: Optional[List[str]]) -> str:
    if not hashtags:
        return text
    tag_str = " ".join(f"#{t.lstrip('#')}" for t in hashtags if t.strip())
    return f"{text}\n\n{tag_str}" if tag_str else text


def _build_ugc_body(
    author:         str,
    commentary:     str,
    visibility:     LinkedInVisibility,
    media:          Optional[List[Dict]] = None,
    media_category: Optional[LinkedInMediaCategory] = None,
) -> Dict[str, Any]:
    """Build the UGC Posts request body."""
    specific_content: Dict[str, Any] = {
        "com.linkedin.ugc.ShareContent": {
            "shareCommentary":  {"text": commentary},
            "shareMediaCategory": (media_category or LinkedInMediaCategory.NONE).value,
        }
    }
    if media:
        specific_content["com.linkedin.ugc.ShareContent"]["media"] = media

    return {
        "author":          author,
        "lifecycleState":  "PUBLISHED",
        "specificContent": specific_content,
        "visibility": {
            "com.linkedin.ugc.MemberNetworkVisibility": visibility.value,
        },
    }


def _download_bytes(url: str) -> bytes:
    """Download image bytes from a public URL."""
    try:
        with httpx.Client(timeout=httpx.Timeout(20.0)) as client:
            resp = client.get(url, follow_redirects=True)
            resp.raise_for_status()
        return resp.content
    except Exception as exc:
        raise LinkedInPublishError(f"Failed to download image from {url}: {exc}") from exc


# ─────────────────────────────────────────────
# FACTORY — used by scheduler_service
# ─────────────────────────────────────────────

def build_linkedin_service(social_account) -> LinkedInService:
    """Construct LinkedInService from a SocialAccount ORM row."""
    author_urn = getattr(social_account, "platform_user_id", None)
    if not author_urn:
        raise LinkedInPublishError(
            "SocialAccount is missing 'platform_user_id' (LinkedIn author URN)."
        )
    return LinkedInService(
        access_token=social_account.access_token,
        author_urn=author_urn,
    )
