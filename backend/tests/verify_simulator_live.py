import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from supabase import create_client
from app.core.config import get_settings
from app.main import app
from app.services.alert_queue import clear_trip_alert_state, pop_recovery_job
from app.services.trip_repository import get_supabase_admin


def verify_simulator_live() -> None:
    settings = get_settings()
    sb_admin = get_supabase_admin()
    sb_anon = create_client(settings.supabase_url, settings.supabase_anon_key)
    client = TestClient(app)

    temp_email = f"sim.live.{uuid.uuid4().hex[:8]}@tripstitch.local"
    temp_password = "TempPassword!123"
    user_id: str | None = None
    trip_id: str | None = None

    try:
        # 1. Authenticate temporary user with real Supabase JWT
        created = sb_admin.auth.admin.create_user(
            {"email": temp_email, "password": temp_password, "email_confirm": True}
        )
        user_id = created.user.id
        sign_in = sb_anon.auth.sign_in_with_password(
            {"email": temp_email, "password": temp_password}
        )
        headers = {"Authorization": f"Bearer {sign_in.session.access_token}"}
        print(f"[1/6] Signed in temporary user: {user_id}")

        # 2. One-click demo trip seed -> GREEN with +85m and +120m buffers
        seed_res = client.post("/api/v1/trips/seed-demo", headers=headers)
        assert seed_res.status_code == 201, seed_res.text
        trip = seed_res.json()
        trip_id = trip["id"]
        assert trip["overall_status"] == "GREEN"
        assert [l["service_number"] for l in trip["legs"]] == ["12015", "6E-204", "HTL-COK-DELUXE"]
        assert trip["legs"][0]["buffer_to_next_mins"] == 85
        print(f"[2/6] Seeded 3-leg demo trip ({trip_id}) -> GREEN (+85m, +120m).")

        # 3. One-click delay injection (+135m on default Leg 1) -> RED + alert + Redis job
        inj_res = client.post(
            "/api/v1/simulator/inject-delay",
            headers=headers,
            json={"trip_id": trip_id, "delay_minutes": 135, "reason": "Dense North India winter fog"},
        )
        assert inj_res.status_code == 200, inj_res.text
        inj_body = inj_res.json()
        assert inj_body["trip"]["overall_status"] == "RED"
        assert inj_body["trip"]["legs"][0]["buffer_to_next_mins"] == -50
        assert inj_body["alert_result"]["alert_dispatched"] is True
        assert inj_body["alert_result"]["recovery_job_queued"] is True
        print("[3/6] Injected +135m delay -> RED (-50m), alert dispatched, recovery job queued.")

        # 4. Repeat click while RED -> duplicate suppressed cleanly; verify GET /api/v1/alerts
        repeat_res = client.post(
            "/api/v1/simulator/inject-delay",
            headers=headers,
            json={"trip_id": trip_id, "delay_minutes": 140},
        )
        assert repeat_res.status_code == 200, repeat_res.text
        assert repeat_res.json()["alert_result"]["suppressed_duplicate"] is True

        alerts_res = client.get("/api/v1/alerts", headers=headers)
        assert alerts_res.status_code == 200, alerts_res.text
        assert alerts_res.json()["count"] == 1

        # Pop the recovery job from Upstash Redis so the queue stays clean for Day 5
        job = pop_recovery_job()
        assert job is not None and job["trip_id"] == trip_id
        print("[4/6] Duplicate click suppressed, GET /api/v1/alerts returned 1 alert, popped valid FIFO job.")

        # 5. Live weather route check
        weather_res = client.get("/api/v1/simulator/weather/DEL-T1", headers=headers)
        assert weather_res.status_code == 200, weather_res.text
        print(
            f"[5/6] Live weather endpoint DEL-T1 -> "
            f"{weather_res.json()['condition_label']} ({weather_res.json()['risk_level']})."
        )

        # 6. Reset simulator -> GREEN (+85m) restored
        reset_res = client.post(
            "/api/v1/simulator/reset",
            headers=headers,
            json={"trip_id": trip_id},
        )
        assert reset_res.status_code == 200, reset_res.text
        reset_body = reset_res.json()
        assert reset_body["trip"]["overall_status"] == "GREEN"
        assert reset_body["trip"]["legs"][0]["buffer_to_next_mins"] == 85
        assert reset_body["alert_result"]["status_recovered"] is True
        print("[6/6] POST /api/v1/simulator/reset restored GREEN (+85m) and reset Redis state.")
        print("LIVE SIMULATOR & DEMO SEEDER VERIFIED SUCCESSFULLY.")
    finally:
        if trip_id:
            clear_trip_alert_state(trip_id, user_id=user_id)
        if user_id:
            sb_admin.auth.admin.delete_user(user_id)
            print("Cleanup complete: temporary auth user, demo trip, and Redis alert keys removed.")


if __name__ == "__main__":
    verify_simulator_live()
