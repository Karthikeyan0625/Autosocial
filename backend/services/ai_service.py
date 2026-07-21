# ═══════════════════════════════════════════════════════════════
# backend/services/ai_service.py — Groq-powered image analysis,
# caption generation, hashtag generation, and content moderation
# ═══════════════════════════════════════════════════════════════

from __future__ import annotations

import base64
import json
import logging
import os
from typing import Any, Dict, List

import httpx

from backend.config import settings

logger = logging.getLogger(__name__)

GROQ_API_KEY  = os.getenv("GROQ_API_KEY")
GROQ_BASE     = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL    = "llama-3.3-70b-versatile"          # fast + free
GROQ_VISION   = "meta-llama/llama-4-scout-17b-16e-instruct"  # vision model

# ─── Platform character limits ────────────────────────────────
_CAPTION_LIMITS: Dict[str, int] = {
    "instagram": 2200,
    "facebook":  63206,
    "twitter":   280,
    "linkedin":  3000,
    "youtube":   5000,
    "tiktok":    2200,
}



def _extract_json(raw: str) -> str:
    """Robustly extract JSON from Groq response."""
    import re
    raw = raw.strip()
    raw = re.sub(r"```json", "", raw)
    raw = re.sub(r"```", "", raw)
    raw = raw.strip()
    start = -1
    end = -1
    for i, c in enumerate(raw):
        if c in ('{', '[') and start == -1:
            start = i
        if c in ('}', ']'):
            end = i
    if start != -1 and end != -1 and end > start:
        return raw[start:end+1].strip()
    return raw

def _read_image_b64(filepath: str) -> tuple[str, str]:
    ext  = filepath.rsplit(".", 1)[-1].lower()
    mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
    with open(filepath, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8"), mime


async def _groq_request(messages: list, model: str = GROQ_MODEL) -> str:
    """Send a request to Groq API and return text response."""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type":  "application/json",
    }
    payload = {
        "model":       model,
        "messages":    messages,
        "max_tokens":  1024,
        "temperature": 0.7,
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(GROQ_BASE, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


# ─── Image Analysis ───────────────────────────────────────────
async def analyze_image(filepath: str) -> Dict[str, Any]:
    try:
        b64, mime = _read_image_b64(filepath)
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:{mime};base64,{b64}"
                        }
                    },
                    {
                        "type": "text",
                        "text": (
                            "Analyse this image for social media use. "
                            "Return JSON only with keys: "
                            "description (string), objects (list of strings), "
                            "mood (string), colors (list of strings), scene_type (string). "
                            "No markdown, no backticks, pure JSON only."
                        )
                    }
                ]
            }
        ]
        raw = await _groq_request(messages, model=GROQ_VISION)
        raw = _extract_json(raw)
        return json.loads(raw)
    except Exception as exc:
        logger.error("analyze_image failed: %s", exc)
        return {
            "description": "Image analysis unavailable",
            "objects":     [],
            "mood":        "neutral",
            "colors":      [],
            "scene_type":  "unknown",
        }


# ─── Caption Generation ───────────────────────────────────────
async def generate_captions(
    image_analysis: Dict[str, Any],
    platforms:      List[str],
    language:       str  = "en",
    brand_tone:     str  = "professional",
    custom_notes:   str | None = None,
) -> Dict[str, str]:
    platform_limits = {p: _CAPTION_LIMITS.get(p, 2000) for p in platforms}
    notes_clause    = f"Extra context: {custom_notes}" if custom_notes else ""

    prompt = (
        f"You are a social media copywriter. Brand tone: {brand_tone}. Language: {language}.\n"
        f"Image context: {json.dumps(image_analysis)}\n"
        f"{notes_clause}\n\n"
        f"Write one caption for each platform listed below. "
        f"Respect character limits strictly. Return JSON only: {{platform: caption}}.\n"
        f"Platforms and limits: {json.dumps(platform_limits)}\n"
        f"No markdown, no backticks, pure JSON only."
    )

    try:
        messages = [{"role": "user", "content": prompt}]
        raw      = await _groq_request(messages)
        raw      = _extract_json(raw)
        data     = json.loads(raw)
        return {p: str(data.get(p, "")) for p in platforms}
    except Exception as exc:
        logger.error("generate_captions failed: %s", exc)
        fallback = image_analysis.get("description", "Check out this post!")
        return {p: fallback for p in platforms}


# ─── Hashtag Generation ───────────────────────────────────────
async def generate_hashtags(
    image_analysis: Dict[str, Any],
    platforms:      List[str],
    language:       str = "en",
) -> Dict[str, Any]:
    prompt = (
        f"Generate social media hashtags for this image. Language: {language}.\n"
        f"Image context: {json.dumps(image_analysis)}\n\n"
        f"Return JSON only with keys: "
        f"'universal' (list of 10 broadly applicable hashtags without #) "
        f"and one key per platform in {platforms} "
        f"(list of 5 platform-specific hashtags each). "
        f"No markdown, no backticks, pure JSON only."
    )

    try:
        messages = [{"role": "user", "content": prompt}]
        raw      = await _groq_request(messages)
        raw = _extract_json(raw)
        return json.loads(raw)
    except Exception as exc:
        logger.error("generate_hashtags failed: %s", exc)
        return {"universal": []}


# ─── Content Moderation ───────────────────────────────────────
async def moderate_content(
    text:           str,
    image_analysis: Dict[str, Any],
) -> Dict[str, Any]:
    combined = f"{text} {image_analysis.get('description', '')}".strip()

    prompt = (
        f"You are a content moderator. Review this text for social media safety:\n"
        f"'{combined}'\n\n"
        f"Return JSON only with keys: "
        f"passed (boolean), flags (list of strings), recommendations (list of strings). "
        f"No markdown, no backticks, pure JSON only."
    )

    try:
        messages = [{"role": "user", "content": prompt}]
        raw      = await _groq_request(messages)
        raw = _extract_json(raw)
        return json.loads(raw)
    except Exception as exc:
        logger.error("moderate_content failed: %s", exc)
        return {"passed": True, "flags": [], "recommendations": []}
