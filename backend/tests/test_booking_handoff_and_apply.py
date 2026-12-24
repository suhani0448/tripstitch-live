import sys
from pathlib import Path
from types import SimpleNamespace

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from app.api import recovery as recovery_api
from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app
from app.services.backup_routes import find_catchable_backups
from app.services.booking_handoff import build_booking_handoff, enrich_plan_with_handoffs

client = TestClient(app)


def _override_user() -> AuthenticatedUser:
    return AuthenticatedUser(id="handoff-user-1", email="handoff@tripstitch.local")


def test_booking_handoff_builds_safe_platform_links_without_pii():
    flight = build_booking_handoff(
        mode="flight",
        carrier_name="IndiGo",
        service_number="6E-512",
        origin_code="DEL-T1",
        destination_code="COK",
        departure_local="2026-12-22T16:45",
    )
    assert "google.com/travel/flights" in flight["primary_url"]
    assert "DEL" in flight["primary_url"] and "COK" in flight["primary_url"]
    assert flight["manage_booking_url"] == "https://www.goindigo.in/plan-b.html"
    assert "PNR" not in flight["primary_url"] and "passenger" not in flight["primary_url"].lower()

    bus = build_booking_handoff(
        mode="bus",
        carrier_name="VRL Travels",
        service_number="VRL-204",
        origin_code="JP",
        destination_code="DEL",
        departure_local="2026-12-22T19:00",
    )
    assert bus["primary_url"] == "https://www.redbus.in/bus-tickets/jaipur-to-delhi"

    train = build_booking_handoff(
        mode="train",
        carrier_name="Indian Railways",
        service_number="12957",
        origin_code="JP",
        destination_code="NDLS",
        departure_local="2026-12-22T16:10",
    )
    assert train["primary_url"] == "https://www.irctc.co.in/nget/train-search"
    assert "CAPTCHA" in (train["handoff_note"] or "")


def test_find_catchable_backups_and_enrich_attach_handoff():
    delayed_train = {
        "mode": "train",
        "destination_code": "NDLS",
        "estimated_arr_utc": "2026-12-22T07:15:00+00:00",  # 12:45 IST
    }
    missed_flight = {
        "mode": "flight",
        "carrier_name": "IndiGo",
        "service_number": "6E-204",
        "origin_code": "DEL-T1",
        "destination_code": "COK",
        "scheduled_dep_utc": "2026-12-22T07:55:00+00:00",  # 13:25 IST
    }
    options = find_catchable_backups(delayed_train, missed_flight, max_options=3)
    assert len(options) >= 2
    assert all(opt.booking_handoff is not None for opt in options)
    assert options[0].booking_handoff.primary_url.startswith("https://")

    legacy_plan = {
        "id": "plan-old",
        "backup_options": [
            {
                "option_id": "opt-1",
                "mode": "flight",
                "carrier_name": "Air India",
                "service_number": "AI-467",
                "origin_code": "DEL-T3",
                "destination_code": "COK",
                "departure_local": "2026-12-22T18:30",
                "arrival_local": "2026-12-22T21:45",
            }
        ],
    }
    enriched = enrich_plan_with_handoffs(legacy_plan)
    assert enriched["backup_options"][0]["booking_handoff"]["manage_booking_url"] == (
        "https://www.airindia.com/in/en/manage.html"
    )


def test_apply_backup_endpoint_success_and_error_codes(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user

    def fake_apply(user_id, trip_id, option_id, plan_id=None):
        if trip_id == "missing":
            raise PermissionError("Trip not found.")
        if option_id == "bad-opt":
            raise ValueError("Backup option 'bad-opt' was not found.")
        return {
            "trip": {
                "id": trip_id,
                "overall_status": "GREEN",
                "legs": [{"id": "leg-2", "service_number": "6E-512"}],
                "evaluation": {
                    "overall_status": "GREEN",
                    "impact_summary": "All connections have safe transfer buffers.",
                    "triggered_by_leg_id": None,
                },
            },
            "replaced_leg": {"carrier_name": "IndiGo", "service_number": "6E-204"},
            "applied_option": {"option_id": option_id, "carrier_name": "IndiGo", "service_number": "6E-512"},
        }

    monkeypatch.setattr(recovery_api, "apply_backup_option_to_trip", fake_apply)
    monkeypatch.setattr(
        recovery_api,
        "evaluate_and_dispatch_alert",
        lambda **kwargs: SimpleNamespace(to_dict=lambda: {"dispatched": False, "reason": "State returned to GREEN."}),
    )

    try:
        ok = client.post(
            "/api/v1/trips/trip-1/recovery/apply-backup",
            json={"option_id": "opt-1", "plan_id": "plan-1"},
        )
        assert ok.status_code == 200
        body = ok.json()
        assert body["status"] == "applied"
        assert body["trip"]["overall_status"] == "GREEN"
        assert body["replaced_leg"]["service_number"] == "6E-204"
        assert body["applied_option"]["service_number"] == "6E-512"

        bad = client.post(
            "/api/v1/trips/trip-1/recovery/apply-backup",
            json={"option_id": "bad-opt"},
        )
        assert bad.status_code == 400

        missing = client.post(
            "/api/v1/trips/missing/recovery/apply-backup",
            json={"option_id": "opt-1"},
        )
        assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()