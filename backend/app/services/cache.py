from functools import lru_cache
import json
from typing import Any
import redis
from redis.exceptions import RedisError
from app.core.config import get_settings

DEFAULT_PARSE_CACHE_TTL_SECS = 60 * 60 * 24  # 24 hours


@lru_cache(maxsize=1)
def _get_redis_client() -> redis.Redis:
    settings = get_settings()
    return redis.from_url(
        settings.upstash_redis_url,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=5,
    )


def _parse_cache_key(user_id: str, file_sha256: str) -> str:
    return f"tripstitch:parse_cache:{user_id.strip().lower()}:{file_sha256.strip().lower()}"


def get_cached_parse_preview(user_id: str, file_sha256: str) -> dict[str, Any] | None:
    """Return cached parsed preview dict if this user already uploaded the exact PDF."""
    key = _parse_cache_key(user_id, file_sha256)
    try:
        raw = _get_redis_client().get(key)
        if not raw:
            return None
        return json.loads(raw)
    except (RedisError, json.JSONDecodeError):
        # Fail-open: never block ticket parsing if Redis is temporarily unavailable
        return None


def set_cached_parse_preview(
    user_id: str,
    file_sha256: str,
    payload: dict[str, Any],
    ttl_seconds: int = DEFAULT_PARSE_CACHE_TTL_SECS,
) -> bool:
    """Cache parsed schedule preview (contains zero PII) in Upstash Redis with TTL."""
    key = _parse_cache_key(user_id, file_sha256)
    try:
        _get_redis_client().set(key, json.dumps(payload), ex=ttl_seconds)
        return True
    except RedisError:
        return False


def delete_cached_parse_preview(user_id: str, file_sha256: str) -> None:
    """Utility helper to remove a cached preview entry (useful for tests/cleanup)."""
    key = _parse_cache_key(user_id, file_sha256)
    try:
        _get_redis_client().delete(key)
    except RedisError:
        pass
