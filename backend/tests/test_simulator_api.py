import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from app.api import simulator as sim_module
from app.api import trips as trips_module
from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app
from app.services.alert_queue import AlertDispatchResult
from app.services.weather_service import WeatherAssessment

client = TestClient(app)


def _override_user() -> AuthenticatedUser:
    return AuthenticatedUser(id="sim-user-1", email="sim@tripstitch.local")


def test_seed_demo_trip_endpoint(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    monkeypatch.setattr(
        trips_module,
        "seed_demo_trip",
        lambda user_id: {
            "id": "demo-trip-1",
            "title": "Jaipur -> Delhi -> Kochi (Demo Trip)",
            "overall_status": "GREEN",
            "legs": [{"service_number": "12015"}, {"service_number": "6E-204"}, {"service_number": "HTL-COK-DELUXE"}],
        },
    )
    try:
        res = client.post("/api/v1/trips/seed-demo")
        assert res.status_code == 201
        body = res.json()
        assert body["overall_status"] == "GREEN"
        assert len(body["legs"]) == 3
    finally:
        app.dependency_overrides.clear()


def test_inject_delay_defaults_to_first_leg_and_dispatches_alert(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    captured = {}

    monkeypatch.setattr(
        sim_module,
        "get_trip_with_legs",
        lambda user_id, trip_id: {
            "id": trip_id,
            "legs": [{"id": "leg-train-1", "service_number": "12015"}],
        },
    )

    def fake_update_delay(user_id, trip_id, leg_id, delay_minutes):
        captured["leg_id"] = leg_id
        captured["delay_minutes"] = delay_minutes
        return {
            "id": trip_id,
            "overall_status": "RED",
            "legs": [{"id": leg_id, "delay_minutes": delay_minutes, "leg_status": "RED"}],
            "evaluation": {
                "overall_status": "RED",
                "impact_summary": "Disruption on 12015 broke 1 connection(s).",
                "triggered_by_leg_id": leg_id,
            },
        }

    monkeypatch.setattr(sim_module, "update_leg_delay", fake_update_delay)
    monkeypatch.setattr(
        sim_module,
        "evaluate_and_dispatch_alert",
        lambda **kwargs: AlertDispatchResult(
            trip_id=kwargs["trip_id"],
            previous_status="GREEN",
            current_status="RED",
            alert_dispatched=True,
            suppressed_duplicate=False,
            status_recovered=False,
            recovery_job_queued=True,
            reason="Status worsened: GREEN -> RED.",
        ),
    )

    try:
        res = client.post(
            "/api/v1/simulator/inject-delay",
            json={"trip_id": "demo-trip-1", "delay_minutes": 135},
        )
        assert res.status_code == 200
        body = res.json()
        assert captured == {"leg_id": "leg-train-1", "delay_minutes": 135}
        assert body["injected_leg_id"] == "leg-train-1"
        assert body["trip"]["overall_status"] == "RED"
        assert body["alert_result"]["recovery_job_queued"] is True
    finally:
        app.dependency_overrides.clear()


def test_inject_delay_returns_404_when_trip_missing(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    monkeypatch.setattr(sim_module, "get_trip_with_legs", lambda user_id, trip_id: None)
    try:
        res = client.post(
            "/api/v1/simulator/inject-delay",
            json={"trip_id": "missing-trip", "delay_minutes": 90},
        )
        assert res.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_reset_simulator_restores_green_status(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    monkeypatch.setattr(
        sim_module,
        "reset_trip_delays",
        lambda user_id, trip_id: {
            "id": trip_id,
            "overall_status": "GREEN",
            "legs": [{"id": "leg-1", "delay_minutes": 0, "leg_status": "GREEN"}],
            "evaluation": {
                "overall_status": "GREEN",
                "impact_summary": "All connections have safe transfer buffers (30+ mins).",
                "triggered_by_leg_id": None,
            },
        },
    )
    monkeypatch.setattr(
        sim_module,
        "evaluate_and_dispatch_alert",
        lambda **kwargs: AlertDispatchResult(
            trip_id=kwargs["trip_id"],
            previous_status="RED",
            current_status="GREEN",
            alert_dispatched=False,
            suppressed_duplicate=False,
            status_recovered=True,
            recovery_job_queued=False,
            reason="Status improved: RED -> GREEN.",
        ),
    )

    try:
        res = client.post("/api/v1/simulator/reset", json={"trip_id": "demo-trip-1"})
        assert res.status_code == 200
        body = res.json()
        assert body["trip"]["overall_status"] == "GREEN"
        assert body["alert_result"]["status_recovered"] is True
    finally:
        app.dependency_overrides.clear()


def test_alerts_and_weather_endpoints(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    monkeypatch.setattr(
        sim_module,
        "get_user_alerts",
        lambda user_id, limit: [{"trip_id": "demo-trip-1", "new_status": "RED"}],
    )
    monkeypatch.setattr(
        sim_module,
        "fetch_hub_weather",
        lambda code: WeatherAssessment(
            hub_code="DEL",
            city_name="New Delhi (IGI Airport)",
            weather_code=45,
            condition_label="Dense Fog",
            temperature_c=11.0,
            precipitation_mm=0.0,
            wind_speed_kmh=6.0,
            risk_level="MODERATE",
            estimated_delay_mins=45,
            source="mock",
            cache_hit=True,
            observed_at_utc="2026-12-20T05:00:00+00:00",
        ),
    )

    try:
        alerts_res = client.get("/api/v1/alerts?limit=5")
        assert alerts_res.status_code == 200
        assert alerts_res.json()["count"] == 1

        weather_res = client.get("/api/v1/simulator/weather/DEL-T1")
        assert weather_res.status_code == 200
        assert weather_res.json()["condition_label"] == "Dense Fog"
    finally:
        app.dependency_overrides.clear()


def test_clear_alerts_endpoint_supports_trip_scope_and_all(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    calls = []

    def fake_clear(user_id, trip_id=None, reset_status=False):
        calls.append((user_id, trip_id, reset_status))
        return 2 if trip_id is None else 1

    monkeypatch.setattr(sim_module, "clear_user_alerts", fake_clear)
    try:
        one = client.delete("/api/v1/alerts?trip_id=demo-trip-1")
        assert one.status_code == 200
        assert one.json() == {"status": "cleared", "trip_id": "demo-trip-1", "removed_count": 1}

        all_res = client.delete("/api/v1/alerts")
        assert all_res.status_code == 200
        assert all_res.json() == {"status": "cleared", "trip_id": None, "removed_count": 2}
        assert calls == [("sim-user-1", "demo-trip-1", False), ("sim-user-1", None, False)]
    finally:
        app.dependency_overrides.clear()
