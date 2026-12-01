import json
import logging
from typing import Any

from redis import asyncio as redis_async

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


class CacheService:
    """Thin async Redis cache wrapper with graceful degradation."""

    def __init__(self):
        self._client = redis_async.from_url(
            settings.REDIS_URL,
            decode_responses=True,
        )

    async def get_json(self, key: str) -> Any | None:
        try:
            raw = await self._client.get(key)
            if raw is None:
                return None
            return json.loads(raw)
        except Exception as exc:
            logger.warning("Redis get_json failed for key %s: %s", key, exc)
            return None

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
        try:
            await self._client.setex(
                key,
                ttl_seconds,
                json.dumps(value, default=str),
            )
        except Exception as exc:
            logger.warning("Redis set_json failed for key %s: %s", key, exc)


_cache_service: CacheService | None = None


def get_cache_service() -> CacheService:
    global _cache_service
    if _cache_service is None:
        _cache_service = CacheService()
    return _cache_service
