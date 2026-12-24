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


DEFAULT_DELAY_REASON_TTL_SECS = 60 * 60 * 24 * 7  # 7 days


def _delay_reason_key(trip_id: str, leg_id: str) -> str:
    return (
        f"tripstitch:delay_reason:"
        f"{str(trip_id).strip().lower()}:{str(leg_id).strip().lower()}"
    )


def set_reported_delay_reason(
    trip_id: str,
    leg_id: str,
    reason: str,
    ttl_seconds: int = DEFAULT_DELAY_REASON_TTL_SECS,
) -> bool:
    """Persist a traveler-reported delay reason in Redis (fail-open, zero PII)."""
    cleaned = str(reason or "").strip()[:120]
    if not cleaned:
        return False
    key = _delay_reason_key(trip_id, leg_id)
    try:
        _get_redis_client().set(key, cleaned, ex=ttl_seconds)
        return True
    except RedisError:
        return False


def get_reported_delay_reason(trip_id: str, leg_id: str) -> str | None:
    """Return the latest reported delay reason for a leg, or None on miss/outage."""
    key = _delay_reason_key(trip_id, leg_id)
    try:
        raw = _get_redis_client().get(key)
        return str(raw).strip() if raw else None
    except RedisError:
        return None


def clear_reported_delay_reason(trip_id: str, leg_id: str) -> None:
    """Remove a stored delay reason once a leg returns on time or is replaced."""
    key = _delay_reason_key(trip_id, leg_id)
    try:
        _get_redis_client().delete(key)
    except RedisError:
        pass


def attach_reported_delay_reasons(
    trip_id: str, legs: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """
    Attach reported_delay_reason onto delayed legs at the API layer so pure
    repository unit tests never touch Redis.
    """
    for leg in legs:
        if not isinstance(leg, dict):
            continue
        leg_id = leg.get("id")
        if leg_id and int(leg.get("delay_minutes") or 0) > 0:
            if not leg.get("reported_delay_reason"):
                reason = get_reported_delay_reason(trip_id, str(leg_id))
                if reason:
                    leg["reported_delay_reason"] = reason
        else:
            leg.pop("reported_delay_reason", None)
    return legs
