# ═══════════════════════════════════════════════════════════════
# backend/services/notification_service.py
# Twilio SMS notifications + n8n workflow triggers
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import httpx

from backend.config import settings

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════
# SMS SERVICE  (Twilio)
# ═══════════════════════════════════════════════════════════════
class SMSService:
    """Send SMS notifications via Twilio REST API."""

    def __init__(self) -> None:
        self._account_sid  = settings.TWILIO_ACCOUNT_SID
        self._auth_token   = settings.TWILIO_AUTH_TOKEN
        self._from_number  = settings.TWILIO_PHONE_NUMBER
        self._base_url     = (
            f"https://api.twilio.com/2010-04-01/Accounts/{self._account_sid}/Messages.json"
        )

    @property
    def _enabled(self) -> bool:
        return bool(self._account_sid and self._auth_token and self._from_number)

    async def _send(self, to: str, body: str) -> bool:
        if not self._enabled:
            logger.warning("SMS not configured — skipping message to %s", to)
            return False
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                resp = await client.post(
                    self._base_url,
                    data={"From": self._from_number, "To": to, "Body": body},
                    auth=(self._account_sid, self._auth_token),
                )
            if resp.status_code not in (200, 201):
                logger.error("Twilio error %s: %s", resp.status_code, resp.text)
                return False
            return True
        except Exception as exc:
            logger.error("SMS send failed: %s", exc)
            return False

    async def send_post_scheduled(
        self,
        to:        str,
        platforms: List[str],
        schedule:  str,
    ) -> bool:
        platform_str = ", ".join(p.capitalize() for p in platforms)
        body = f"✅ AutoSocial: Your post has been scheduled for {platform_str} — {schedule}."
        return await self._send(to, body)

    async def send_post_success(
        self,
        to:       str,
        platform: str,
        label:    str,
    ) -> bool:
        body = f"🎉 AutoSocial: '{label}' was published successfully on {platform.capitalize()}!"
        return await self._send(to, body)

    async def send_post_failed(
        self,
        to:       str,
        platform: str,
        reason:   str,
    ) -> bool:
        body = (
            f"⚠️ AutoSocial: Your post failed to publish on {platform.capitalize()}. "
            f"Reason: {reason}"
        )
        return await self._send(to, body)

    async def send_custom(self, to: str, message: str) -> bool:
        return await self._send(to, message)


# ═══════════════════════════════════════════════════════════════
# N8N SERVICE  (Webhook triggers)
# ═══════════════════════════════════════════════════════════════
class N8NService:
    """Trigger n8n workflows via webhook."""

    def __init__(self) -> None:
        self._webhook_url = settings.N8N_WEBHOOK_URL
        self._api_key     = settings.N8N_API_KEY

    @property
    def _headers(self) -> Dict[str, str]:
        h = {"Content-Type": "application/json"}
        if self._api_key:
            h["X-N8N-API-KEY"] = self._api_key
        return h

    async def _post(self, endpoint: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        url = f"{self._webhook_url.rstrip('/')}/{endpoint.lstrip('/')}"
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(url, json=payload, headers=self._headers)
            resp.raise_for_status()
            return resp.json() if resp.content else {}
        except Exception as exc:
            logger.error("n8n webhook call to %s failed: %s", url, exc)
            raise

    async def trigger_post_workflow(
        self,
        post_id:       int,
        user_id:       int,
        image_url:     Optional[str],
        platforms:     List[str],
        captions:      Dict[str, str],
        hashtags:      Dict[str, Any],
        scheduled_at:  Optional[str],
        publish_now:   bool,
        mobile_number: Optional[str],
    ) -> Dict[str, Any]:
        payload = {
            "event":         "post.create",
            "post_id":       post_id,
            "user_id":       user_id,
            "image_url":     image_url,
            "platforms":     platforms,
            "captions":      captions,
            "hashtags":      hashtags,
            "scheduled_at":  scheduled_at,
            "publish_now":   publish_now,
            "mobile_number": mobile_number,
        }
        return await self._post("/social-posting", payload)

    async def trigger_retry_workflow(
        self,
        post_id:  int,
        platform: str,
        attempt:  int,
    ) -> Dict[str, Any]:
        payload = {
            "event":    "post.retry",
            "post_id":  post_id,
            "platform": platform,
            "attempt":  attempt,
        }
        return await self._post("/retry-handler", payload)


# ─── Singletons imported by routers ───────────────────────────
sms_service = SMSService()
n8n_service = N8NService()