import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from app.api import legs as legs_module
from app.api import trips as trips_module
from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app

TICKETS_DIR = ROOT_DIR / "sample_data" / "tickets"
client = TestClient(app)


def _override_user() -> AuthenticatedUser:
    return AuthenticatedUser(id="test-user-123", email="test@tripstitch.local")


def test_health_and_unauthenticated_rejection():
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"

    unauth = client.get("/api/v1/trips")
    assert unauth.status_code == 401


def test_parse_preview_rejects_disguised_exe_upload():
    app.dependency_overrides[get_current_user] = _override_user
    try:
        res = client.post(
            "/api/v1/legs/parse-preview",
            files={"file": ("ticket.pdf", b"MZ\x90\x00not-a-pdf", "application/pdf")},
        )
        assert res.status_code == 400
        assert "Invalid file format" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_parse_preview_uses_redis_cache_and_flags_duplicates(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    cached_data = {
        "extraction": {
            "legs": [
                {
                    "mode": "train",
                    "carrier_name": "Indian Railways",
                    "service_number": "12015",
                    "origin_code": "JP",
                    "destination_code": "NDLS",
                    "departure_local": "2026-12-20T06:00",
                    "arrival_local": "2026-12-20T10:30",
                    "timezone": "Asia/Kolkata",
                    "fare_tier": "AC Chair Car (CC)",
                    "support_email": "care@irctc.co.in",
                    "checkin_cutoff_mins": 20,
                }
            ],
            "warnings": [],
        },
        "redaction_counts": {"names": 1, "booking_refs": 2},
    }

    def fail_if_llm_called(*args, **kwargs):
        raise AssertionError("LLM should NOT be called on a Redis cache hit!")

    monkeypatch.setattr(legs_module, "get_cached_parse_preview", lambda u, h: cached_data)
    monkeypatch.setattr(legs_module, "parse_raw_text", fail_if_llm_called)
    monkeypatch.setattr(
        legs_module,
        "find_existing_fingerprints",
        lambda user_id, trip_id, fingerprints: set(fingerprints),
    )

    try:
        pdf_bytes = (TICKETS_DIR / "01_train_jaipur_delhi.pdf").read_bytes()
        res = client.post(
            "/api/v1/legs/parse-preview",
            data={"trip_id": "trip-abc"},
            files={"file": ("01_train_jaipur_delhi.pdf", pdf_bytes, "application/pdf")},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["cache_hit"] is True
        assert len(body["legs"]) == 1
        assert body["legs"][0]["is_duplicate"] is True
        assert body["legs"][0]["leg"]["service_number"] == "12015"
    finally:
        app.dependency_overrides.clear()


def test_confirm_legs_runs_batch_upsert_and_single_recalculation(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    saved_calls = []
    recalc_calls = []

    def fake_upsert(user_id, trip_id, leg, recalculate=True):
        saved_calls.append((user_id, trip_id, leg.service_number, recalculate))
        return {"service_number": leg.service_number, "leg_order": 1}

    def fake_recalc(user_id, trip_id):
        recalc_calls.append((user_id, trip_id))
        return {
            "id": trip_id,
            "overall_status": "GREEN",
            "legs": [{"service_number": "12015", "leg_order": 1, "leg_status": "GREEN"}],
            "evaluation": {"overall_status": "GREEN", "broken_connections_count": 0},
        }

    monkeypatch.setattr(legs_module, "upsert_trip_leg", fake_upsert)
    monkeypatch.setattr(legs_module, "recalculate_and_persist_trip", fake_recalc)

    try:
        res = client.post(
            "/api/v1/legs/confirm",
            json={
                "trip_id": "trip-abc",
                "legs": [
                    {
                        "mode": "train",
                        "carrier_name": "Indian Railways",
                        "service_number": "12015",
                        "origin_code": "JP",
                        "destination_code": "NDLS",
                        "departure_local": "2026-12-20T06:00",
                        "arrival_local": "2026-12-20T10:30",
                    }
                ],
            },
        )
        assert res.status_code == 200
        body = res.json()
        assert body["saved_count"] == 1
        assert body["overall_status"] == "GREEN"
        assert saved_calls == [("test-user-123", "trip-abc", "12015", False)]
        assert recalc_calls == [("test-user-123", "trip-abc")]
    finally:
        app.dependency_overrides.clear()


def test_recalculate_trip_endpoint_returns_evaluation_and_404_on_missing(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user

    def fake_recalc(user_id, trip_id):
        if trip_id == "missing-trip":
            raise PermissionError("Trip 'missing-trip' not found for user.")
        return {
            "id": trip_id,
            "overall_status": "RED",
            "legs": [],
            "evaluation": {"overall_status": "RED", "broken_connections_count": 1},
        }

    monkeypatch.setattr(trips_module, "recalculate_and_persist_trip", fake_recalc)

    try:
        ok_res = client.post("/api/v1/trips/trip-xyz/recalculate")
        assert ok_res.status_code == 200
        assert ok_res.json()["overall_status"] == "RED"
        assert ok_res.json()["evaluation"]["broken_connections_count"] == 1

        not_found = client.post("/api/v1/trips/missing-trip/recalculate")
        assert not_found.status_code == 404
    finally:
        app.dependency_overrides.clear()
