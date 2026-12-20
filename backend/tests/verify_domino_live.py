import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from supabase import create_client
from app.core.config import get_settings
from app.main import app
from app.services.trip_repository import get_supabase_admin, update_leg_delay


def verify_domino_live() -> None:
    settings = get_settings()
    sb_admin = get_supabase_admin()
    sb_anon = create_client(settings.supabase_url, settings.supabase_anon_key)
    client = TestClient(app)

    temp_email = f"domino.smoke.{uuid.uuid4().hex[:8]}@tripstitch.local"
    temp_password = "TempPassword!123"
    user_id: str | None = None

    try:
        # 1. Create temp user & obtain real Supabase JWT
        created = sb_admin.auth.admin.create_user(
            {"email": temp_email, "password": temp_password, "email_confirm": True}
        )
        user_id = created.user.id
        sign_in = sb_anon.auth.sign_in_with_password(
            {"email": temp_email, "password": temp_password}
        )
        headers = {"Authorization": f"Bearer {sign_in.session.access_token}"}
        print(f"[1/5] Authenticated temporary user: {user_id}")

        # 2. Create Jaipur -> Delhi -> Kochi trip
        trip_res = client.post(
            "/api/v1/trips",
            headers=headers,
            json={"title": "Jaipur -> Delhi -> Kochi Domino Test"},
        )
        assert trip_res.status_code == 201, trip_res.text
        trip_id = trip_res.json()["id"]

        # 3. Confirm all 3 legs in one batch (intentionally out of order to verify sorting + math)
        confirm_res = client.post(
            "/api/v1/legs/confirm",
            headers=headers,
            json={
                "trip_id": trip_id,
                "legs": [
                    {
                        "mode": "hotel",
                        "carrier_name": "Kochi Transit Hotel",
                        "service_number": "HTL-COK-DELUXE",
                        "origin_code": "COK",
                        "destination_code": "COK",
                        "departure_local": "2026-12-20T20:00",
                        "arrival_local": "2026-12-21T11:00",
                        "fare_tier": "Prepaid Room Only",
                        "support_email": "frontdesk@kochitransithotel.example.com",
                    },
                    {
                        "mode": "train",
                        "carrier_name": "Indian Railways",
                        "service_number": "12015",
                        "origin_code": "JP",
                        "destination_code": "NDLS",
                        "departure_local": "2026-12-20T06:00",
                        "arrival_local": "2026-12-20T10:30",
                        "fare_tier": "AC Chair Car (CC)",
                        "support_email": "care@irctc.co.in",
                    },
                    {
                        "mode": "flight",
                        "carrier_name": "IndiGo",
                        "service_number": "6E-204",
                        "origin_code": "DEL-T1",
                        "destination_code": "COK",
                        "departure_local": "2026-12-20T14:00",
                        "arrival_local": "2026-12-20T17:15",
                        "fare_tier": "Saver Fare",
                        "support_email": "customer.relations@goindigo.in",
                    },
                ],
            },
        )
        assert confirm_res.status_code == 200, confirm_res.text
        body = confirm_res.json()
        assert body["overall_status"] == "GREEN"
        assert [l["service_number"] for l in body["legs"]] == ["12015", "6E-204", "HTL-COK-DELUXE"]
        assert body["legs"][0]["buffer_to_next_mins"] == 85
        assert body["legs"][1]["buffer_to_next_mins"] == 120
        assert body["legs"][2]["buffer_to_next_mins"] is None
        print("[2/5] Confirmed 3-leg itinerary -> Persisted GREEN buffers (+85m, +120m).")

        # 4. Inject a 135-minute train delay and verify RED domino cascade in DB + API
        train_leg_id = body["legs"][0]["id"]
        update_leg_delay(user_id=user_id, trip_id=trip_id, leg_id=train_leg_id, delay_minutes=135)

        get_res = client.get(f"/api/v1/trips/{trip_id}", headers=headers)
        assert get_res.status_code == 200, get_res.text
        delayed_trip = get_res.json()
        assert delayed_trip["overall_status"] == "RED"
        assert delayed_trip["legs"][0]["leg_status"] == "RED"
        assert delayed_trip["legs"][0]["buffer_to_next_mins"] == -50
        assert delayed_trip["legs"][1]["leg_status"] == "RED"
        assert delayed_trip["legs"][2]["leg_status"] == "YELLOW"
        assert delayed_trip["evaluation"]["triggered_by_leg_id"] == train_leg_id
        print("[3/5] 135m train delay persisted RED cascade -> Train(RED, -50m) -> Flight(RED) -> Hotel(YELLOW).")

        # 5. Clear delay and call POST /api/v1/trips/{trip_id}/recalculate -> must restore GREEN
        sb_admin.table("trip_legs").update({"delay_minutes": 0}).eq("id", train_leg_id).execute()
        recalc_res = client.post(f"/api/v1/trips/{trip_id}/recalculate", headers=headers)
        assert recalc_res.status_code == 200, recalc_res.text
        recovered = recalc_res.json()
        assert recovered["overall_status"] == "GREEN"
        assert [l["leg_status"] for l in recovered["legs"]] == ["GREEN", "GREEN", "GREEN"]
        assert recovered["legs"][0]["buffer_to_next_mins"] == 85
        print("[4/5] POST /api/v1/trips/{trip_id}/recalculate restored GREEN (+85m) cleanly.")
        print("[5/5] LIVE DOMINO PERSISTENCE & RECALCULATION VERIFIED SUCCESSFULLY.")
    finally:
        if user_id:
            sb_admin.auth.admin.delete_user(user_id)
            print("Cleanup complete: temporary auth user, trip, and legs removed.")


if __name__ == "__main__":
    verify_domino_live()
