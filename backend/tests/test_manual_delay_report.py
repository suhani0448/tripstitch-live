import sys
from pathlib import Path
from types import SimpleNamespace

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from redis.exceptions import RedisError
from app.api import trips as trips_api
from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app
from app.services import cache
from app.services.recovery_repository import retire_active_recovery_plans
from app.services.rights_and_checklist import build_passenger_rights

client = TestClient(app)


def _override_user() -> AuthenticatedUser:
    return AuthenticatedUser(id="delay-user-1", email="delay@tripstitch.local")


def _sample_trip(trip_id: str = "trip-1") -> dict:
    return {
        "id": trip_id,
        "user_id": "delay-user-1",
        "overall_status": "GREEN",
        "legs": [
            {
                "id": "leg-train",
                "mode": "train",
                "service_number": "12015",
                "delay_minutes": 0,
            },
            {
                "id": "leg-hotel",
                "mode": "hotel",
                "service_number": "HTL-COK-DELUXE",
                "delay_minutes": 0,
            },
        ],
    }


def test_report_leg_delay_updates_delay_saves_reason_and_retires_stale_plan(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    calls = {"retired": [], "reason_set": [], "alert": None}

    monkeypatch.setattr(trips_api, "get_trip_with_legs", lambda user_id, trip_id: _sample_trip(trip_id))
    monkeypatch.setattr(
        trips_api,
        "update_leg_delay",
        lambda user_id, trip_id, leg_id, delay_minutes: {
            "id": trip_id,
            "overall_status": "RED",
            "legs": [
                {"id": "leg-train", "mode": "train", "service_number": "12015", "delay_minutes": delay_minutes},
                {"id": "leg-hotel", "mode": "hotel", "service_number": "HTL-COK-DELUXE", "delay_minutes": 0},
            ],
            "active_recovery_plan": {"id": "stale-plan"},
            "evaluation": {
                "overall_status": "RED",
                "impact_summary": "Train 12015 delayed 105m breaking flight connection.",
                "triggered_by_leg_id": "leg-train",
            },
        },
    )
    monkeypatch.setattr(trips_api, "retire_active_recovery_plans", lambda trip_id: calls["retired"].append(trip_id))
    monkeypatch.setattr(
        trips_api,
        "set_reported_delay_reason",
        lambda trip_id, leg_id, reason: calls["reason_set"].append((trip_id, leg_id, reason)),
    )
    monkeypatch.setattr(trips_api, "attach_reported_delay_reasons", lambda trip_id, legs: legs)
    monkeypatch.setattr(
        trips_api,
        "evaluate_and_dispatch_alert",
        lambda **kwargs: (
            calls.__setitem__("alert", kwargs)
            or SimpleNamespace(to_dict=lambda: {"alert_dispatched": True})
        ),
    )

    try:
        res = client.post(
            "/api/v1/trips/trip-1/legs/leg-train/delay",
            json={"delay_minutes": 105, "reason": "Dense fog / bad weather"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["delay_minutes"] == 105
        assert body["reason"] == "Dense fog / bad weather"
        assert body["trip"]["active_recovery_plan"] is None
        assert body["trip"]["legs"][0]["reported_delay_reason"] == "Dense fog / bad weather"
        assert calls["retired"] == ["trip-1"]
        assert calls["reason_set"] == [("trip-1", "leg-train", "Dense fog / bad weather")]
        assert calls["alert"]["trigger_source"] == "manual_report"
    finally:
        app.dependency_overrides.clear()


def test_report_leg_delay_zero_clears_reason_and_rejects_hotel_or_invalid_inputs(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    cleared = []

    trip_with_delay = _sample_trip("trip-1")
    trip_with_delay["legs"][0]["delay_minutes"] = 90

    monkeypatch.setattr(
        trips_api,
        "get_trip_with_legs",
        lambda user_id, trip_id: None if trip_id == "missing" else trip_with_delay,
    )
    monkeypatch.setattr(
        trips_api,
        "update_leg_delay",
        lambda user_id, trip_id, leg_id, delay_minutes: {
            "id": trip_id,
            "overall_status": "GREEN",
            "legs": [
                {"id": "leg-train", "mode": "train", "service_number": "12015", "delay_minutes": 0},
            ],
            "evaluation": {
                "overall_status": "GREEN",
                "impact_summary": "All connections have safe transfer buffers (30+ mins).",
                "triggered_by_leg_id": None,
            },
        },
    )
    monkeypatch.setattr(trips_api, "retire_active_recovery_plans", lambda trip_id: None)
    monkeypatch.setattr(trips_api, "clear_reported_delay_reason", lambda trip_id, leg_id: cleared.append((trip_id, leg_id)))
    monkeypatch.setattr(trips_api, "attach_reported_delay_reasons", lambda trip_id, legs: legs)
    monkeypatch.setattr(
        trips_api,
        "evaluate_and_dispatch_alert",
        lambda **kwargs: SimpleNamespace(to_dict=lambda: {"status_recovered": True}),
    )

    try:
        # Resetting delay to 0 clears reason
        ok = client.post("/api/v1/trips/trip-1/legs/leg-train/delay", json={"delay_minutes": 0})
        assert ok.status_code == 200
        assert ok.json()["reason"] == "Marked back on time"
        assert cleared == [("trip-1", "leg-train")]

        # Rejects hotel stop
        hotel_res = client.post("/api/v1/trips/trip-1/legs/leg-hotel/delay", json={"delay_minutes": 30})
        assert hotel_res.status_code == 400

        # Rejects unknown leg / unknown trip
        assert client.post("/api/v1/trips/trip-1/legs/bad-leg/delay", json={"delay_minutes": 30}).status_code == 404
        assert client.post("/api/v1/trips/missing/legs/leg-train/delay", json={"delay_minutes": 30}).status_code == 404

        # Rejects out-of-range delay values
        assert client.post("/api/v1/trips/trip-1/legs/leg-train/delay", json={"delay_minutes": -5}).status_code == 422
        assert client.post("/api/v1/trips/trip-1/legs/leg-train/delay", json={"delay_minutes": 900}).status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_attach_reported_delay_reasons_fails_open_on_redis_error(monkeypatch):
    class BrokenRedis:
        def get(self, _key):
            raise RedisError("Redis offline")

    monkeypatch.setattr(cache, "_get_redis_client", lambda: BrokenRedis())
    legs = [
        {"id": "leg-1", "delay_minutes": 90},
        {"id": "leg-2", "delay_minutes": 0, "reported_delay_reason": "stale"},
    ]
    result = cache.attach_reported_delay_reasons("trip-1", legs)
    assert "reported_delay_reason" not in result[0]
    assert "reported_delay_reason" not in result[1]


def test_explicit_reported_reason_overrides_summary_for_dgca_weather_classification():
    base_leg = {
        "id": "leg-1",
        "leg_order": 1,
        "mode": "flight",
        "carrier_name": "IndiGo",
        "service_number": "6E-204",
        "scheduled_dep_utc": "2026-12-23T05:00:00+00:00",
        "scheduled_arr_utc": "2026-12-23T07:00:00+00:00",  # 2h block -> 2h meal threshold
        "delay_minutes": 150,
    }

    # Explicit weather reason triggers weather-delay notice even with neutral summary
    weather_rights = build_passenger_rights(
        {"impact_summary": "Flight delayed 150 mins."},
        [{**base_leg, "reported_delay_reason": "Dense fog / bad weather"}],
        {},
    )
    assert any("Weather Delay" in b["label"] for b in weather_rights["badges"])

    # Explicit operational reason grants Free Meals even if an older summary mentioned fog
    ops_rights = build_passenger_rights(
        {"impact_summary": "Previous fog note."},
        [{**base_leg, "reported_delay_reason": "Late incoming aircraft / train"}],
        {},
    )
    assert any("Free Meals Eligible (DGCA)" == b["label"] for b in ops_rights["badges"])


def test_retire_active_recovery_plans_only_updates_target_trip():
    rows = [
        {"id": "p1", "trip_id": "trip-a", "is_resolved": False},
        {"id": "p2", "trip_id": "trip-b", "is_resolved": False},
    ]

    class FakeTable:
        def __init__(self):
            self.filters = []
            self.payload = None

        def update(self, payload):
            self.payload = payload
            return self

        def eq(self, col, val):
            self.filters.append((col, val))
            return self

        def execute(self):
            for r in rows:
                if all(r.get(c) == v for c, v in self.filters):
                    r.update(self.payload)
            return SimpleNamespace(data=[])

    class FakeClient:
        def table(self, _name):
            return FakeTable()

    retire_active_recovery_plans("trip-a", client=FakeClient())
    assert rows[0]["is_resolved"] is True
    assert rows[1]["is_resolved"] is False