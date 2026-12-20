import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from redis.exceptions import ConnectionError as RedisConnectionError
from app.services import cache
from app.services.fingerprint import compute_leg_fingerprint, local_to_utc_iso


def test_fingerprint_is_deterministic_and_handles_schedule_time_revision():
    fp_original = compute_leg_fingerprint(
        user_id="user-1",
        trip_id="trip-1",
        mode="flight",
        service_number="6e-204",
        origin_code="del-t1",
        departure_local="2026-12-20T14:00",
    )
    fp_revised_time = compute_leg_fingerprint(
        user_id="user-1",
        trip_id="trip-1",
        mode="FLIGHT",
        service_number=" 6E-204 ",
        origin_code="DEL-T1",
        departure_local="2026-12-20T14:35",
    )
    fp_next_day = compute_leg_fingerprint(
        user_id="user-1",
        trip_id="trip-1",
        mode="flight",
        service_number="6E-204",
        origin_code="DEL-T1",
        departure_local="2026-12-21T14:00",
    )
    fp_other_user = compute_leg_fingerprint(
        user_id="user-2",
        trip_id="trip-1",
        mode="flight",
        service_number="6E-204",
        origin_code="DEL-T1",
        departure_local="2026-12-20T14:00",
    )

    assert len(fp_original) == 64
    assert fp_original == fp_revised_time
    assert fp_original != fp_next_day
    assert fp_original != fp_other_user


def test_local_to_utc_handles_ist_and_overnight_rollover():
    # 14:00 IST (UTC+5:30) -> 08:30 UTC same day
    assert local_to_utc_iso("2026-12-20T14:00", "Asia/Kolkata") == "2026-12-20T08:30:00+00:00"
    # 01:30 IST on Dec 23 -> 20:00 UTC on Dec 22 (crosses midnight backward cleanly)
    assert local_to_utc_iso("2026-12-23T01:30", "Asia/Kolkata") == "2026-12-22T20:00:00+00:00"


def test_redis_cache_fails_open_when_redis_is_unreachable(monkeypatch):
    class BrokenRedis:
        def get(self, key):
            raise RedisConnectionError("Simulated Redis outage")

        def set(self, key, value, ex=None):
            raise RedisConnectionError("Simulated Redis outage")

    monkeypatch.setattr(cache, "_get_redis_client", lambda: BrokenRedis())
    assert cache.get_cached_parse_preview("u1", "abc123") is None
    assert cache.set_cached_parse_preview("u1", "abc123", {"legs": []}) is False
