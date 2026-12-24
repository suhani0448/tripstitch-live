import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from redis.exceptions import ConnectionError as RedisConnectionError
from app.services import alert_queue
from app.services.weather_service import WeatherAssessment
from worker.app.tasks import watchdog


class FakeRedis:
    """Minimal in-memory Redis double supporting string and list commands for unit tests."""

    def __init__(self) -> None:
        self.kv: dict[str, str] = {}
        self.lists: dict[str, list[str]] = {}

    def get(self, key: str):
        return self.kv.get(key)

    def set(self, key: str, value: str, ex: int | None = None):
        self.kv[key] = value
        return True

    def delete(self, *keys: str):
        for k in keys:
            self.kv.pop(k, None)
            self.lists.pop(k, None)

    def lpush(self, key: str, value: str):
        self.lists.setdefault(key, []).insert(0, value)
        return len(self.lists[key])

    def rpush(self, key: str, value: str):
        self.lists.setdefault(key, []).append(value)
        return len(self.lists[key])

    def lpop(self, key: str):
        lst = self.lists.get(key)
        if not lst:
            return None
        return lst.pop(0)

    def ltrim(self, key: str, start: int, end: int):
        if key in self.lists:
            self.lists[key] = self.lists[key][start : end + 1]

    def lrange(self, key: str, start: int, end: int):
        return self.lists.get(key, [])[start : end + 1]

    def expire(self, key: str, ttl: int):
        return True


def _fake_weather(hub_code: str, risk: str = "NONE", delay: int = 0) -> WeatherAssessment:
    return WeatherAssessment(
        hub_code=hub_code,
        city_name=hub_code,
        weather_code=0,
        condition_label="Clear" if delay == 0 else "Severe Storm",
        temperature_c=22.0,
        precipitation_mm=0.0,
        wind_speed_kmh=8.0,
        risk_level=risk,  # type: ignore[arg-type]
        estimated_delay_mins=delay,
        source="mock",
        cache_hit=False,
        observed_at_utc="2026-12-20T05:00:00+00:00",
    )


def test_alert_state_machine_deduplicates_and_resets_on_recovery(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(alert_queue, "_get_redis_client", lambda: fake_redis)

    # 1. GREEN -> GREEN: silent
    r1 = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "GREEN", "All good.")
    assert not r1.alert_dispatched and not r1.suppressed_duplicate and not r1.recovery_job_queued

    # 2. GREEN -> YELLOW: alerts user, does NOT queue AI recovery yet
    r2 = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "YELLOW", "Tight buffer (+20m).")
    assert r2.alert_dispatched is True
    assert r2.recovery_job_queued is False

    # 3. YELLOW -> YELLOW: suppressed duplicate
    r3 = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "YELLOW", "Still tight (+20m).")
    assert r3.alert_dispatched is False
    assert r3.suppressed_duplicate is True

    # 4. YELLOW -> RED: alerts user AND queues AI recovery job
    r4 = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "RED", "Missed 6E-204!", triggered_by_leg_id="leg-1")
    assert r4.alert_dispatched is True
    assert r4.recovery_job_queued is True

    # 5. RED -> RED: suppressed duplicate, NO second recovery job
    r5 = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "RED", "Still missed!", triggered_by_leg_id="leg-1")
    assert r5.alert_dispatched is False
    assert r5.suppressed_duplicate is True
    assert r5.recovery_job_queued is False
    assert len(fake_redis.lists[alert_queue.RECOVERY_QUEUE_KEY]) == 1

    # 6. RED -> GREEN: recovers cleanly, logs a recovery event, and resets state
    r6 = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "GREEN", "Rebooked safely.")
    assert r6.status_recovered is True
    assert r6.alert_dispatched is False
    after_recovery = alert_queue.get_user_alerts("u1")
    assert after_recovery[0]["is_recovery"] is True
    assert after_recovery[0]["previous_status"] == "RED"
    assert after_recovery[0]["new_status"] == "GREEN"

    # 7. New GREEN -> RED later: alerts again!
    r7 = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "RED", "New disruption!", triggered_by_leg_id="leg-2")
    assert r7.alert_dispatched is True
    assert r7.recovery_job_queued is True
    assert len(alert_queue.get_user_alerts("u1")) == 4


def test_alert_queue_fails_open_on_redis_outage(monkeypatch):
    class BrokenRedis:
        def __getattr__(self, name):
            def _boom(*args, **kwargs):
                raise RedisConnectionError("Simulated Redis outage")
            return _boom

    monkeypatch.setattr(alert_queue, "_get_redis_client", lambda: BrokenRedis())
    res = alert_queue.evaluate_and_dispatch_alert("t1", "u1", "RED", "Broken connection.")
    assert res.alert_dispatched is True
    assert res.recovery_job_queued is False
    assert alert_queue.pop_recovery_job() is None


def test_watchdog_preserves_larger_existing_delay_under_clear_weather(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(alert_queue, "_get_redis_client", lambda: fake_redis)

    updated_legs = []

    class FakeTable:
        def __init__(self, rows):
            self.rows = rows

        def select(self, *args):
            return self

        def eq(self, *args):
            return self

        def order(self, *args, **kwargs):
            return self

        def update(self, payload):
            updated_legs.append(payload)
            return self

        def execute(self):
            return type("Res", (), {"data": self.rows})()

    class FakeSB:
        def table(self, name):
            if name == "trip_legs":
                return FakeTable(
                    [
                        {
                            "id": "leg-1",
                            "mode": "train",
                            "origin_code": "JP",
                            "destination_code": "NDLS",
                            "delay_minutes": 135,
                        }
                    ]
                )
            return FakeTable([])

    monkeypatch.setattr(
        watchdog,
        "recalculate_and_persist_trip",
        lambda user_id, trip_id, client=None: {
            "overall_status": "RED",
            "evaluation": {
                "overall_status": "RED",
                "impact_summary": "Train delayed 135m.",
                "triggered_by_leg_id": "leg-1",
            },
        },
    )

    result = watchdog.check_single_trip(
        trip_id="trip-1",
        user_id="user-1",
        sb=FakeSB(),
        weather_fetcher=lambda code: _fake_weather(code, risk="NONE", delay=0),
    )
    assert updated_legs == []  # Clear weather (0m) MUST NOT overwrite 135m delay
    assert result.weather_delays_applied == 0
    assert result.alert_result.alert_dispatched is True
    assert result.alert_result.recovery_job_queued is True


def test_watchdog_applies_severe_weather_delay_and_skips_hotels(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(alert_queue, "_get_redis_client", lambda: fake_redis)

    updated_payloads = []
    weather_checked_codes = []

    class FakeTable:
        def __init__(self, rows):
            self.rows = rows

        def select(self, *args):
            return self

        def eq(self, *args):
            return self

        def order(self, *args, **kwargs):
            return self

        def update(self, payload):
            updated_payloads.append(payload)
            return self

        def execute(self):
            return type("Res", (), {"data": self.rows})()

    class FakeSB:
        def table(self, name):
            if name == "trip_legs":
                return FakeTable(
                    [
                        {
                            "id": "leg-train",
                            "mode": "train",
                            "origin_code": "JP",
                            "destination_code": "NDLS",
                            "delay_minutes": 0,
                        },
                        {
                            "id": "leg-hotel",
                            "mode": "hotel",
                            "origin_code": "COK",
                            "destination_code": "COK",
                            "delay_minutes": 0,
                        },
                    ]
                )
            return FakeTable([])

    def fake_fetcher(code: str) -> WeatherAssessment:
        weather_checked_codes.append(code)
        if code == "NDLS":
            return _fake_weather(code, risk="SEVERE", delay=90)
        return _fake_weather(code, risk="NONE", delay=0)

    monkeypatch.setattr(
        watchdog,
        "recalculate_and_persist_trip",
        lambda user_id, trip_id, client=None: {
            "overall_status": "RED",
            "evaluation": {
                "overall_status": "RED",
                "impact_summary": "Storm at NDLS broke connection.",
                "triggered_by_leg_id": "leg-train",
            },
        },
    )

    result = watchdog.check_single_trip(
        trip_id="trip-storm",
        user_id="user-1",
        sb=FakeSB(),
        weather_fetcher=fake_fetcher,
    )
    assert "COK" not in weather_checked_codes  # Hotel leg skipped
    assert result.weather_delays_applied == 1
    assert updated_payloads[0]["delay_minutes"] == 90
    assert result.alert_result.recovery_job_queued is True


def test_recovery_job_fifo_pop_roundtrip(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(alert_queue, "_get_redis_client", lambda: fake_redis)

    assert alert_queue.enqueue_recovery_job("trip-1", "user-1", "leg-1", "Broken #1") is True
    assert alert_queue.enqueue_recovery_job("trip-2", "user-2", "leg-2", "Broken #2") is True

    first = alert_queue.pop_recovery_job()
    second = alert_queue.pop_recovery_job()
    third = alert_queue.pop_recovery_job()

    assert first is not None and first["trip_id"] == "trip-1"
    assert second is not None and second["trip_id"] == "trip-2"
    assert third is None


def test_clear_user_alerts_scopes_to_single_trip_or_all(monkeypatch):
    fake_redis = FakeRedis()
    monkeypatch.setattr(alert_queue, "_get_redis_client", lambda: fake_redis)

    alert_queue.evaluate_and_dispatch_alert("trip-a", "u1", "RED", "Trip A broken")
    alert_queue.evaluate_and_dispatch_alert("trip-b", "u1", "RED", "Trip B broken")
    assert len(alert_queue.get_user_alerts("u1")) == 2

    removed = alert_queue.clear_user_alerts("u1", trip_id="trip-a", reset_status=True)
    assert removed == 1
    remaining = alert_queue.get_user_alerts("u1")
    assert [a["trip_id"] for a in remaining] == ["trip-b"]
    assert alert_queue.get_last_alerted_status("trip-a") == "GREEN"
    assert alert_queue.get_last_alerted_status("trip-b") == "RED"

    removed_all = alert_queue.clear_user_alerts("u1")
    assert removed_all == 1
    assert alert_queue.get_user_alerts("u1") == []
