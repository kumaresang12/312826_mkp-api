"""Redis-backed session access for inherited Canvas cookie authentication."""

from __future__ import annotations

import json
import logging
from typing import Any, Optional

import redis.asyncio as aioredis

from config.config import (
    AUTH_SESSION_KEY_TEMPLATES,
    AUTH_SESSION_TOUCH_TTL,
    REDIS_PASSWORD,
    REDIS_URL,
    SESSION_TTL_SECONDS,
)

logger = logging.getLogger(__name__)

_redis_client: Optional[aioredis.Redis] = None


def get_redis() -> aioredis.Redis:
    """Return (or lazily create) the shared async Redis client."""
    global _redis_client
    if _redis_client is None:
        if not REDIS_URL:
            raise RuntimeError("REDIS_URL is not configured for session auth")
        _redis_client = aioredis.from_url(
            REDIS_URL,
            password=REDIS_PASSWORD or None,
            decode_responses=True,
        )
    return _redis_client


async def close_redis() -> None:
    """Close the Redis connection (call on app shutdown)."""
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


def _candidate_session_keys(session_id: str) -> list[str]:
    keys: list[str] = []
    for template in AUTH_SESSION_KEY_TEMPLATES.split(","):
        tpl = template.strip()
        if not tpl:
            continue
        if "{session_id}" in tpl:
            keys.append(tpl.replace("{session_id}", session_id))
        else:
            keys.append(f"{tpl}{session_id}")
    return keys


async def get_session(session_id: str) -> Optional[dict[str, Any]]:
    """Return session data or None if not found / expired."""
    redis = get_redis()
    for key in _candidate_session_keys(session_id):
        raw = await redis.get(key)
        if raw is None:
            continue
        try:
            return json.loads(raw)
        except ValueError:
            logger.warning("Session payload is not valid JSON for key=%s", key)
            return None
    return None


async def refresh_session_ttl(session_id: str) -> None:
    """Optionally extend TTL of an existing session (sliding window)."""
    if not AUTH_SESSION_TOUCH_TTL:
        return

    redis = get_redis()
    for key in _candidate_session_keys(session_id):
        await redis.expire(key, SESSION_TTL_SECONDS)
