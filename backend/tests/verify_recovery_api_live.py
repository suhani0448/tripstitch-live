import os
import sys
import uuid
from pathlib import Path

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "true"

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from supabase import create_client
from app.core.config import get_settings
from app.main import app
from app.services.alert_queue import clear_trip_alert_state, pop_recovery_job
from app.services.trip_repository import get_supabase_admin


def verify_recovery_api_live() -> None:
    settings = get_settings()
    sb_admin = get_supabase_admin()
    sb_anon = create_client(settings.supabase_url, settings.supabase_anon_key)
    client = TestClient(app)

    temp_email = f"rec.api.{uuid.uuid4().hex[:8]}@tripstitch.local"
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
        print(f"[1/5] Signed in temporary user: {user_id}")

        # 2. Seed demo trip & inject +135m fog delay -> RED
        seed_res = client.post("/api/v1/trips/seed-demo", headers=headers)
        assert seed_res.status_code == 201, seed_res.text
        trip_id = seed_res.json()["id"]

        inj_res = client.post(
            "/api/v1/simulator/inject-delay",
            headers=headers,
            json={"trip_id": trip_id, "delay_minutes": 135},
        )
        assert inj_res.status_code == 200, inj_res.text
        assert inj_res.json()["trip"]["overall_status"] == "RED"
        # Drain the queued Redis job from the simulator so the queue stays clean
        pop_recovery_job()
        print(f"[2/5] Seeded demo trip ({trip_id}) and injected +135m RED disruption.")

        # 3. Trigger on-demand LangGraph recovery via POST /api/v1/trips/{trip_id}/recover
        rec_res = client.post(f"/api/v1/trips/{trip_id}/recover", headers=headers)
        assert rec_res.status_code == 200, rec_res.text
        plan = rec_res.json()["recovery_plan"]
        plan_id = plan["id"]
        assert len(plan["backup_options"]) == 3
        assert len(plan["email_drafts"]) >= 1
        print(
            f"[3/5] POST /trips/{{id}}/recover generated plan {plan_id} "
            f"(backups={len(plan['backup_options'])}, drafts={len(plan['email_drafts'])})."
        )

        # 4. Fetch active recovery plan via GET /api/v1/trips/{trip_id}/recovery
        get_res = client.get(f"/api/v1/trips/{trip_id}/recovery", headers=headers)
        assert get_res.status_code == 200, get_res.text
        assert get_res.json()["active_recovery_plan"]["id"] == plan_id
        print("[4/5] GET /trips/{id}/recovery returned the active recovery plan cleanly.")

        # 5. Resolve plan via POST /api/v1/recovery/{plan_id}/resolve & confirm active is now None
        resolve_res = client.post(f"/api/v1/recovery/{plan_id}/resolve", headers=headers)
        assert resolve_res.status_code == 200, resolve_res.text
        assert resolve_res.json()["recovery_plan"]["is_resolved"] is True

        after_res = client.get(f"/api/v1/trips/{trip_id}/recovery", headers=headers)
        assert after_res.status_code == 200
        assert after_res.json()["active_recovery_plan"] is None
        print("[5/5] POST /recovery/{plan_id}/resolve marked plan resolved; active plan is now None.")
        print("LIVE RECOVERY API VERIFIED SUCCESSFULLY.")
    finally:
        if trip_id:
            clear_trip_alert_state(trip_id, user_id=user_id)
        if user_id:
            sb_admin.auth.admin.delete_user(user_id)
            print("Cleanup complete: temporary auth user, trip, recovery plan, and Redis keys removed.")


if __name__ == "__main__":
    verify_recovery_api_live()
