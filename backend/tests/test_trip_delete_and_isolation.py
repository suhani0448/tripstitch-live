import sys
from pathlib import Path
from types import SimpleNamespace

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

import pytest
from fastapi.testclient import TestClient
from app.api import trips as trips_api
from app.core.auth import AuthenticatedUser, get_current_user
from app.main import app
from app.services.recovery_repository import apply_backup_option_to_trip
from app.services.trip_repository import delete_trip

client = TestClient(app)


class FakeQuery:
    def __init__(self, store: dict[str, list[dict]], table_name: str):
        self.store = store
        self.table_name = table_name
        self.op = "select"
        self.payload = None
        self.filters: list[tuple[str, object]] = []
        self.order_col: str | None = None
        self.order_desc = False
        self.limit_n: int | None = None

    def select(self, *_args):
        self.op = "select"
        return self

    def update(self, payload: dict):
        self.op = "update"
        self.payload = payload
        return self

    def delete(self):
        self.op = "delete"
        return self

    def eq(self, col: str, val: object):
        self.filters.append((col, val))
        return self

    def order(self, col: str, desc: bool = False):
        self.order_col = col
        self.order_desc = desc
        return self

    def limit(self, n: int):
        self.limit_n = n
        return self

    def _matches(self, row: dict) -> bool:
        return all(row.get(col) == val for col, val in self.filters)

    def execute(self):
        rows = self.store[self.table_name]
        if self.op == "select":
            matched = [dict(r) for r in rows if self._matches(r)]
            if self.order_col:
                matched.sort(key=lambda r: r.get(self.order_col) or "", reverse=self.order_desc)
            if self.limit_n is not None:
                matched = matched[: self.limit_n]
            return SimpleNamespace(data=matched)

        if self.op == "update":
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(self.payload)
                    updated.append(dict(r))
            return SimpleNamespace(data=updated)

        if self.op == "delete":
            kept, removed = [], []
            for r in rows:
                if self._matches(r):
                    removed.append(dict(r))
                else:
                    kept.append(r)
            self.store[self.table_name] = kept
            return SimpleNamespace(data=removed)

        raise AssertionError(f"Unsupported op: {self.op}")


class FakeSupabase:
    def __init__(self, store: dict[str, list[dict]]):
        self.store = store

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self.store, name)


def _override_user() -> AuthenticatedUser:
    return AuthenticatedUser(id="user-1", email="traveler@tripstitch.local")


def test_delete_trip_endpoint_returns_200_or_404(monkeypatch):
    app.dependency_overrides[get_current_user] = _override_user

    def fake_delete(user_id, trip_id):
        if trip_id == "other-users-trip":
            raise PermissionError("Trip not found for user.")
        return {"id": trip_id, "title": "Jaipur -> Delhi -> Kochi"}

    cleared_trips = []
    monkeypatch.setattr(trips_api, "delete_trip", fake_delete)
    monkeypatch.setattr(
        trips_api,
        "clear_user_alerts",
        lambda user_id, trip_id=None, reset_status=False: cleared_trips.append((trip_id, reset_status)) or 0,
    )
    try:
        ok = client.delete("/api/v1/trips/trip-a")
        assert ok.status_code == 200
        assert ok.json() == {
            "status": "deleted",
            "deleted_trip_id": "trip-a",
            "title": "Jaipur -> Delhi -> Kochi",
        }

        assert cleared_trips == [("trip-a", True)]

        missing = client.delete("/api/v1/trips/other-users-trip")
        assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_delete_trip_isolates_other_trips_and_other_users():
    store = {
        "trips": [
            {"id": "trip-a", "user_id": "user-1", "title": "Trip A", "overall_status": "RED"},
            {"id": "trip-b", "user_id": "user-1", "title": "Trip B", "overall_status": "GREEN"},
            {"id": "trip-c", "user_id": "user-2", "title": "Other User Trip", "overall_status": "GREEN"},
        ],
        "trip_legs": [
            {"id": "leg-a1", "trip_id": "trip-a", "user_id": "user-1"},
            {"id": "leg-b1", "trip_id": "trip-b", "user_id": "user-1"},
            {"id": "leg-c1", "trip_id": "trip-c", "user_id": "user-2"},
        ],
        "recovery_plans": [
            {"id": "plan-a", "trip_id": "trip-a", "is_resolved": False},
            {"id": "plan-b", "trip_id": "trip-b", "is_resolved": False},
        ],
    }
    sb = FakeSupabase(store)

    # User 2 cannot delete User 1's trip
    with pytest.raises(PermissionError):
        delete_trip(user_id="user-2", trip_id="trip-a", client=sb)
    assert len(store["trips"]) == 3

    # User 1 deletes Trip A -> Trip B and User 2's Trip C remain 100% untouched
    removed = delete_trip(user_id="user-1", trip_id="trip-a", client=sb)
    assert removed["id"] == "trip-a"
    assert [t["id"] for t in store["trips"]] == ["trip-b", "trip-c"]
    assert [l["id"] for l in store["trip_legs"]] == ["leg-b1", "leg-c1"]
    assert [p["id"] for p in store["recovery_plans"]] == ["plan-b"]


def test_apply_backup_isolates_trip_b_and_blocks_second_tab_replay():
    store = {
        "trips": [
            {"id": "trip-a", "user_id": "user-1", "title": "Trip A", "overall_status": "RED"},
            {"id": "trip-b", "user_id": "user-1", "title": "Trip B", "overall_status": "GREEN"},
        ],
        "trip_legs": [
            {
                "id": "leg-a1",
                "trip_id": "trip-a",
                "user_id": "user-1",
                "leg_order": 1,
                "mode": "train",
                "carrier_name": "Indian Railways",
                "service_number": "12015",
                "origin_code": "JP",
                "destination_code": "NDLS",
                "scheduled_dep_utc": "2026-12-22T00:30:00+00:00",
                "scheduled_arr_utc": "2026-12-22T05:00:00+00:00",
                "estimated_arr_utc": "2026-12-22T07:15:00+00:00",
                "delay_minutes": 135,
            },
            {
                "id": "leg-a2",
                "trip_id": "trip-a",
                "user_id": "user-1",
                "leg_order": 2,
                "mode": "flight",
                "carrier_name": "IndiGo",
                "service_number": "6E-204",
                "origin_code": "DEL-T1",
                "destination_code": "COK",
                "scheduled_dep_utc": "2026-12-22T07:55:00+00:00",
                "scheduled_arr_utc": "2026-12-22T11:05:00+00:00",
                "estimated_arr_utc": "2026-12-22T11:05:00+00:00",
                "delay_minutes": 0,
            },
            {
                "id": "leg-b1",
                "trip_id": "trip-b",
                "user_id": "user-1",
                "leg_order": 1,
                "mode": "flight",
                "carrier_name": "IndiGo",
                "service_number": "6E-999",
                "origin_code": "BOM",
                "destination_code": "BLR",
                "scheduled_dep_utc": "2026-12-23T04:00:00+00:00",
                "scheduled_arr_utc": "2026-12-23T05:45:00+00:00",
                "estimated_arr_utc": "2026-12-23T05:45:00+00:00",
                "delay_minutes": 0,
            },
        ],
        "recovery_plans": [
            {
                "id": "plan-a",
                "trip_id": "trip-a",
                "triggered_by_leg_id": "leg-a1",
                "is_resolved": False,
                "created_at": "2026-12-22T06:00:00+00:00",
                "backup_options": [
                    {
                        "option_id": "opt-1",
                        "mode": "flight",
                        "carrier_name": "IndiGo",
                        "service_number": "6E-512",
                        "origin_code": "DEL-T1",
                        "destination_code": "COK",
                        "departure_local": "2026-12-22T16:45",
                        "arrival_local": "2026-12-22T20:00",
                        "is_catalog_verified": True,
                    }
                ],
            }
        ],
    }
    sb = FakeSupabase(store)

    # First apply succeeds on Trip A and leaves Trip B completely untouched
    result = apply_backup_option_to_trip(
        user_id="user-1",
        trip_id="trip-a",
        option_id="opt-1",
        plan_id="plan-a",
        client=sb,
    )
    assert result["applied_option"]["service_number"] == "6E-512"
    assert store["recovery_plans"][0]["is_resolved"] is True
    assert store["trip_legs"][1]["service_number"] == "6E-512"
    assert store["trip_legs"][2]["service_number"] == "6E-999"  # Trip B untouched

    # Second-tab replay with the same resolved plan_id is rejected cleanly
    with pytest.raises(ValueError, match="already been applied or resolved"):
        apply_backup_option_to_trip(
            user_id="user-1",
            trip_id="trip-a",
            option_id="opt-1",
            plan_id="plan-a",
            client=sb,
        )