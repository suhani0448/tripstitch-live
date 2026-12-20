import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from app.api import recovery as recovery_api
from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app
from app.models.recovery import RecoveryPlanOutput

client = TestClient(app)


def _override_user() -> AuthenticatedUser:
    return AuthenticatedUser(id="rec-user-1", email="rec@tripstitch.local")


def test_trigger_recovery_rejects_green_trip_with_400(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    monkeypatch.setattr(
        recovery_api,
        "get_trip_with_legs",
        lambda user_id, trip_id: {
            "id": trip_id,
            "overall_status": "GREEN",
            "legs": [],
        },
    )
    try:
        res = client.post("/api/v1/trips/trip-green/recover")
        assert res.status_code == 400
        assert "only generated for RED" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_trigger_recovery_runs_agent_and_saves_plan_on_red_trip(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user
    monkeypatch.setattr(
        recovery_api,
        "get_trip_with_legs",
        lambda user_id, trip_id: {
            "id": trip_id,
            "overall_status": "RED",
            "legs": [{"id": "leg-1"}],
            "evaluation": {"triggered_by_leg_id": "leg-1"},
        },
    )
    monkeypatch.setattr(
        recovery_api,
        "run_recovery_agent",
        lambda trip: RecoveryPlanOutput(
            impact_summary="Train 12015 delayed 135m breaking flight 6E-204.",
            recommended_action="Rebook onto IndiGo 6E-512 and notify Kochi Transit Hotel.",
            backup_options=[],
            email_drafts=[],
        ),
    )
    monkeypatch.setattr(
        recovery_api,
        "save_recovery_plan",
        lambda trip_id, triggered_by_leg_id, plan: {
            "id": "plan-123",
            "trip_id": trip_id,
            "triggered_by_leg_id": triggered_by_leg_id,
            "is_resolved": False,
        },
    )

    try:
        res = client.post("/api/v1/trips/trip-red/recover")
        assert res.status_code == 200
        body = res.json()
        assert body["trip_id"] == "trip-red"
        assert body["recovery_plan"]["id"] == "plan-123"
    finally:
        app.dependency_overrides.clear()


def test_get_active_recovery_plan_returns_plan_or_404(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user

    def fake_get_active(user_id, trip_id):
        if trip_id == "missing-trip":
            raise PermissionError("Trip not found.")
        return {"id": "plan-123", "trip_id": trip_id, "is_resolved": False}

    monkeypatch.setattr(recovery_api, "get_active_recovery_plan", fake_get_active)

    try:
        ok_res = client.get("/api/v1/trips/trip-red/recovery")
        assert ok_res.status_code == 200
        assert ok_res.json()["active_recovery_plan"]["id"] == "plan-123"

        not_found = client.get("/api/v1/trips/missing-trip/recovery")
        assert not_found.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_resolve_recovery_plan_marks_resolved_or_404(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user

    def fake_resolve(user_id, plan_id):
        if plan_id == "missing-plan":
            raise PermissionError("Plan not found.")
        return {"id": plan_id, "is_resolved": True}

    monkeypatch.setattr(recovery_api, "resolve_recovery_plan", fake_resolve)

    try:
        ok_res = client.post("/api/v1/recovery/plan-123/resolve")
        assert ok_res.status_code == 200
        assert ok_res.json()["status"] == "resolved"
        assert ok_res.json()["recovery_plan"]["is_resolved"] is True

        not_found = client.post("/api/v1/recovery/missing-plan/resolve")
        assert not_found.status_code == 404
    finally:
        app.dependency_overrides.clear()
