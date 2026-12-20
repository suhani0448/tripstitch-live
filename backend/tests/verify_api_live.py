import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from fastapi.testclient import TestClient
from supabase import create_client
from app.core.config import get_settings
from app.main import app
from app.services.cache import delete_cached_parse_preview
from app.services.trip_repository import get_supabase_admin

TICKETS_DIR = ROOT_DIR / "sample_data" / "tickets"


def verify_api_live() -> None:
    settings = get_settings()
    sb_admin = get_supabase_admin()
    # Separate anon client for sign-in so we never mutate the admin client's session
    sb_anon = create_client(settings.supabase_url, settings.supabase_anon_key)
    client = TestClient(app)

    temp_email = f"api.smoke.{uuid.uuid4().hex[:8]}@tripstitch.local"
    temp_password = "TempPassword!123"
    user_id: str | None = None
    file_sha256: str | None = None

    try:
        # 1. Create temp user & obtain a real Supabase JWT access token
        created = sb_admin.auth.admin.create_user(
            {"email": temp_email, "password": temp_password, "email_confirm": True}
        )
        user_id = created.user.id
        sign_in = sb_anon.auth.sign_in_with_password(
            {"email": temp_email, "password": temp_password}
        )
        jwt_token = sign_in.session.access_token
        headers = {"Authorization": f"Bearer {jwt_token}"}
        print(f"[1/6] Obtained real Supabase JWT for temp user: {user_id}")

        # 2. Create a trip via POST /api/v1/trips
        trip_res = client.post(
            "/api/v1/trips",
            headers=headers,
            json={"title": "Jaipur to Kochi Live API Test"},
        )
        assert trip_res.status_code == 201, trip_res.text
        trip_id = trip_res.json()["id"]
        print(f"[2/6] Created trip via API: {trip_id}")

        # 3. Upload Train PDF #1 (Cold call -> Groq LLM -> caches in Redis)
        pdf_bytes = (TICKETS_DIR / "01_train_jaipur_delhi.pdf").read_bytes()
        preview_1 = client.post(
            "/api/v1/legs/parse-preview",
            headers=headers,
            data={"trip_id": trip_id},
            files={"file": ("01_train_jaipur_delhi.pdf", pdf_bytes, "application/pdf")},
        )
        assert preview_1.status_code == 200, preview_1.text
        p1_body = preview_1.json()
        file_sha256 = p1_body["file_sha256"]
        assert p1_body["cache_hit"] is False
        assert p1_body["legs"][0]["is_duplicate"] is False
        assert p1_body["legs"][0]["leg"]["service_number"] == "12015"
        print(f"[3/6] Cold PDF parse-preview succeeded (cache_hit=False, redactions={p1_body['redaction_counts']}).")

        # 4. Confirm & Save leg via POST /api/v1/legs/confirm (Human-in-the-loop Checkpoint 1)
        confirm_res = client.post(
            "/api/v1/legs/confirm",
            headers=headers,
            json={"trip_id": trip_id, "legs": [p1_body["legs"][0]["leg"]]},
        )
        assert confirm_res.status_code == 200, confirm_res.text
        assert confirm_res.json()["saved_count"] == 1
        print("[4/6] Confirmed leg saved to Supabase via POST /api/v1/legs/confirm.")

        # 5. Re-upload the EXACT same PDF -> must hit Redis cache AND flag is_duplicate=True!
        preview_2 = client.post(
            "/api/v1/legs/parse-preview",
            headers=headers,
            data={"trip_id": trip_id},
            files={"file": ("01_train_jaipur_delhi.pdf", pdf_bytes, "application/pdf")},
        )
        assert preview_2.status_code == 200, preview_2.text
        p2_body = preview_2.json()
        assert p2_body["cache_hit"] is True, "Expected Redis cache hit on second identical PDF upload!"
        assert p2_body["legs"][0]["is_duplicate"] is True, "Expected is_duplicate=True after leg was confirmed!"
        print("[5/6] Second identical PDF upload hit Redis cache (cache_hit=True) AND flagged is_duplicate=True.")

        # 6. Fetch stitched trip via GET /api/v1/trips/{trip_id}
        get_res = client.get(f"/api/v1/trips/{trip_id}", headers=headers)
        assert get_res.status_code == 200, get_res.text
        trip_data = get_res.json()
        assert len(trip_data["legs"]) == 1
        assert trip_data["legs"][0]["service_number"] == "12015"
        print("[6/6] GET /api/v1/trips/{trip_id} returned stitched trip with 1 saved leg.")
        print("LIVE FASTAPI GATEWAY VERIFIED SUCCESSFULLY.")
    finally:
        if user_id and file_sha256:
            delete_cached_parse_preview(user_id, file_sha256)
        if user_id:
            sb_admin.auth.admin.delete_user(user_id)
            print("Cleanup complete: temporary auth user, trip, legs, and Redis cache key removed.")


if __name__ == "__main__":
    verify_api_live()
