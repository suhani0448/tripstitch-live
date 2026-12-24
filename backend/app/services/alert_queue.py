from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from typing import Any
from redis.exceptions import RedisError
from app.services.buffer_engine import STATUS_SEVERITY, StatusLevel
from app.services.cache import _get_redis_client

ALERT_STATE_TTL_SECS = 60 * 60 * 24 * 7  # 7 days
MAX_USER_ALERTS_STORED = 50
RECOVERY_QUEUE_KEY = "tripstitch:recovery_queue"


@dataclass(frozen=True)
class AlertDispatchResult:
    trip_id: str
    previous_status: StatusLevel
    current_status: StatusLevel
    alert_dispatched: bool
    suppressed_duplicate: bool
    status_recovered: bool
    recovery_job_queued: bool
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _trip_status_key(trip_id: str) -> str:
    return f"tripstitch:trip_status:{trip_id.strip().lower()}"


def _user_alerts_key(user_id: str) -> str:
    return f"tripstitch:alerts:{user_id.strip().lower()}"


def _push_user_alert_record(user_id: str, alert_record: dict[str, Any]) -> None:
    """Append a notification entry to the user's bounded Redis alert feed (fail-open)."""
    try:
        client = _get_redis_client()
        user_key = _user_alerts_key(user_id)
        client.lpush(user_key, json.dumps(alert_record))
        client.ltrim(user_key, 0, MAX_USER_ALERTS_STORED - 1)
        client.expire(user_key, ALERT_STATE_TTL_SECS)
    except RedisError:
        pass


def get_last_alerted_status(trip_id: str) -> StatusLevel:
    """Return the last recorded alert status for a trip (defaults to GREEN)."""
    try:
        raw = _get_redis_client().get(_trip_status_key(trip_id))
        if raw in STATUS_SEVERITY:
            return raw  # type: ignore[return-value]
    except RedisError:
        pass
    return "GREEN"


def set_last_alerted_status(trip_id: str, status: StatusLevel) -> bool:
    """Persist the trip's latest evaluated status in Upstash Redis."""
    try:
        _get_redis_client().set(_trip_status_key(trip_id), status, ex=ALERT_STATE_TTL_SECS)
        return True
    except RedisError:
        return False


def enqueue_recovery_job(
    trip_id: str,
    user_id: str,
    triggered_by_leg_id: str | None,
    impact_summary: str,
    trigger_source: str = "watchdog",
    queue_key: str = RECOVERY_QUEUE_KEY,
) -> bool:
    """Push an asynchronous AI recovery job onto the Redis FIFO queue for the worker."""
    job = {
        "trip_id": trip_id,
        "user_id": user_id,
        "triggered_by_leg_id": triggered_by_leg_id,
        "impact_summary": impact_summary,
        "trigger_source": trigger_source,
        "queued_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    try:
        _get_redis_client().rpush(queue_key, json.dumps(job))
        return True
    except RedisError:
        return False


def pop_recovery_job(queue_key: str = RECOVERY_QUEUE_KEY) -> dict[str, Any] | None:
    """Pop the oldest recovery job from the Redis FIFO queue (non-blocking)."""
    try:
        raw = _get_redis_client().lpop(queue_key)
        if not raw:
            return None
        return json.loads(raw)
    except (RedisError, json.JSONDecodeError):
        return None


def get_user_alerts(user_id: str, limit: int = 30) -> list[dict[str, Any]]:
    """Fetch recent deduplicated disruption and recovery notifications for a user."""
    try:
        items = _get_redis_client().lrange(_user_alerts_key(user_id), 0, max(0, limit - 1))
        return [json.loads(item) for item in items]
    except (RedisError, json.JSONDecodeError):
        return []


def clear_user_alerts(
    user_id: str,
    trip_id: str | None = None,
    reset_status: bool = False,
) -> int:
    """
    Clear stored alert feed entries for a user (either all alerts or strictly one trip_id).
    Optionally removes the trip's status deduplication key when a trip is deleted.
    """
    try:
        client = _get_redis_client()
        user_key = _user_alerts_key(user_id)

        if trip_id is None:
            existing = client.lrange(user_key, 0, MAX_USER_ALERTS_STORED - 1)
            client.delete(user_key)
            return len(existing)

        existing = client.lrange(user_key, 0, MAX_USER_ALERTS_STORED - 1)
        kept: list[str] = []
        removed = 0
        for raw_item in existing:
            try:
                parsed = json.loads(raw_item)
            except json.JSONDecodeError:
                continue
            if str(parsed.get("trip_id") or "") == str(trip_id):
                removed += 1
            else:
                kept.append(raw_item)

        if removed > 0:
            client.delete(user_key)
            for item in kept:
                client.rpush(user_key, item)
            if kept:
                client.expire(user_key, ALERT_STATE_TTL_SECS)

        if reset_status:
            client.delete(_trip_status_key(trip_id))

        return removed
    except RedisError:
        return 0


def clear_trip_alert_state(
    trip_id: str,
    user_id: str | None = None,
    queue_key: str | None = None,
) -> None:
    """Clean up Redis alert keys (used by reset endpoints and live smoke tests)."""
    try:
        client = _get_redis_client()
        client.delete(_trip_status_key(trip_id))
        if user_id:
            client.delete(_user_alerts_key(user_id))
        if queue_key:
            client.delete(queue_key)
    except RedisError:
        pass


def evaluate_and_dispatch_alert(
    trip_id: str,
    user_id: str,
    current_status: StatusLevel,
    impact_summary: str,
    triggered_by_leg_id: str | None = None,
    trigger_source: str = "watchdog",
    queue_key: str = RECOVERY_QUEUE_KEY,
) -> AlertDispatchResult:
    """
    Anti-spam state machine:
      - Worsened (e.g., GREEN -> YELLOW / RED, YELLOW -> RED): dispatch alert;
        enqueue AI recovery job if current_status == RED.
      - Unchanged while YELLOW/RED: suppress duplicate alert and skip re-queuing.
      - Improved (e.g., RED -> GREEN, RED -> YELLOW): log a clean recovery event in
        the user's feed and reset stored status for future checks.
    """
    previous_status = get_last_alerted_status(trip_id)
    prev_sev = STATUS_SEVERITY[previous_status]
    curr_sev = STATUS_SEVERITY[current_status]

    set_last_alerted_status(trip_id, current_status)

    if curr_sev > prev_sev:
        alert_record = {
            "trip_id": trip_id,
            "previous_status": previous_status,
            "new_status": current_status,
            "impact_summary": impact_summary,
            "triggered_by_leg_id": triggered_by_leg_id,
            "trigger_source": trigger_source,
            "is_recovery": False,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        _push_user_alert_record(user_id, alert_record)

        recovery_queued = False
        if current_status == "RED":
            recovery_queued = enqueue_recovery_job(
                trip_id=trip_id,
                user_id=user_id,
                triggered_by_leg_id=triggered_by_leg_id,
                impact_summary=impact_summary,
                trigger_source=trigger_source,
                queue_key=queue_key,
            )

        return AlertDispatchResult(
            trip_id=trip_id,
            previous_status=previous_status,
            current_status=current_status,
            alert_dispatched=True,
            suppressed_duplicate=False,
            status_recovered=False,
            recovery_job_queued=recovery_queued,
            reason=f"Status worsened: {previous_status} -> {current_status}.",
        )

    if curr_sev < prev_sev:
        recovery_record = {
            "trip_id": trip_id,
            "previous_status": previous_status,
            "new_status": current_status,
            "impact_summary": impact_summary,
            "triggered_by_leg_id": triggered_by_leg_id,
            "trigger_source": trigger_source,
            "is_recovery": True,
            "created_at_utc": datetime.now(timezone.utc).isoformat(),
        }
        _push_user_alert_record(user_id, recovery_record)

        return AlertDispatchResult(
            trip_id=trip_id,
            previous_status=previous_status,
            current_status=current_status,
            alert_dispatched=False,
            suppressed_duplicate=False,
            status_recovered=True,
            recovery_job_queued=False,
            reason=f"Status improved: {previous_status} -> {current_status}.",
        )

    if current_status != "GREEN":
        return AlertDispatchResult(
            trip_id=trip_id,
            previous_status=previous_status,
            current_status=current_status,
            alert_dispatched=False,
            suppressed_duplicate=True,
            status_recovered=False,
            recovery_job_queued=False,
            reason=f"Suppressed duplicate {current_status} alert (no state change).",
        )

    return AlertDispatchResult(
        trip_id=trip_id,
        previous_status=previous_status,
        current_status=current_status,
        alert_dispatched=False,
        suppressed_duplicate=False,
        status_recovered=False,
        recovery_job_queued=False,
        reason="Trip remains GREEN; no action required.",
    )