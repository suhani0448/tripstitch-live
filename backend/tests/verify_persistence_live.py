import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.models.ticket import ExtractedLeg
from app.services.cache import (
    delete_cached_parse_preview,
    get_cached_parse_preview,
    set_cached_parse_preview,
)
from app.services.trip_repository import (
    create_trip,
    find_existing_fingerprints,
    get_supabase_admin,
    get_trip_with_legs,
    upsert_trip_leg,
)


def verify_live_persistence() -> None:
    sb = get_supabase_admin()
    temp_email = f"smoke.{uuid.uuid4().hex[:8]}@tripstitch.local"
    fake_file_hash = uuid.uuid4().hex + uuid.uuid4().hex
    user_id: str | None = None

    try:
        # 1. Create a temporary auth user to satisfy trips.user_id FK cleanly
        created_user = sb.auth.admin.create_user(
            {"email": temp_email, "password": "TempPassword!123", "email_confirm": True}
        )
        user_id = created_user.user.id
        print(f"[1/5] Created temporary test user: {user_id}")

        # 2. Verify Upstash Redis file-hash cache round-trip
        sample_payload = {"legs": [{"service_number": "6E-204"}], "warnings": []}
        assert set_cached_parse_preview(user_id, fake_file_hash, sample_payload, ttl_seconds=60)
        cached = get_cached_parse_preview(user_id, fake_file_hash)
        assert cached == sample_payload, f"Cache mismatch: {cached}"
        print("[2/5] Upstash Redis file-hash cache write/read verified.")

        # 3. Create a trip and insert Leg 2 (Flight) BEFORE Leg 1 (Train) to test auto-ordering
        trip = create_trip(user_id, "Jaipur to Kochi Persistence Test")
        trip_id = trip["id"]

        flight_leg = ExtractedLeg(
            mode="flight",
            carrier_name="IndiGo",
            service_number="6E-204",
            origin_code="DEL-T1",
            destination_code="COK",
            departure_local="2026-12-20T14:00",
            arrival_local="2026-12-20T17:15",
            fare_tier="Saver Fare",
            support_email="customer.relations@goindigo.in",
        )
        train_leg = ExtractedLeg(
            mode="train",
            carrier_name="Indian Railways",
            service_number="12015",
            origin_code="JP",
            destination_code="NDLS",
            departure_local="2026-12-20T06:00",
            arrival_local="2026-12-20T10:30",
            fare_tier="AC Chair Car (CC)",
            support_email="care@irctc.co.in",
        )

        saved_flight = upsert_trip_leg(user_id, trip_id, flight_leg)
        upsert_trip_leg(user_id, trip_id, train_leg)

        full_trip = get_trip_with_legs(user_id, trip_id)
        assert len(full_trip["legs"]) == 2
        assert [l["service_number"] for l in full_trip["legs"]] == ["12015", "6E-204"]
        assert [l["leg_order"] for l in full_trip["legs"]] == [1, 2]
        print("[3/5] Out-of-order upload auto-sequenced chronologically: 12015 (#1) -> 6E-204 (#2).")

        # 4. Verify duplicate detection before save
        existing_fps = find_existing_fingerprints(user_id, trip_id, [saved_flight["leg_fingerprint"]])
        assert saved_flight["leg_fingerprint"] in existing_fps
        print("[4/5] Pre-save duplicate fingerprint detection verified.")

        # 5. Re-upload the same flight with a revised departure time (14:00 -> 14:30) -> must UPSERT, not duplicate!
        revised_flight = flight_leg.model_copy(
            update={"departure_local": "2026-12-20T14:30", "arrival_local": "2026-12-20T17:45"}
        )
        upsert_trip_leg(user_id, trip_id, revised_flight)

        updated_trip = get_trip_with_legs(user_id, trip_id)
        assert len(updated_trip["legs"]) == 2, f"Duplicate created! Found {len(updated_trip['legs'])} legs."
        flight_after = updated_trip["legs"][1]
        assert flight_after["scheduled_dep_utc"].startswith("2026-12-20T09:00:00"), (
            f"Expected revised UTC time 09:00:00, got {flight_after['scheduled_dep_utc']}"
        )
        print("[5/5] Idempotent UPSERT verified: row count stayed 2 and schedule updated cleanly.")
        print("LIVE PERSISTENCE & DEDUPLICATION VERIFIED SUCCESSFULLY.")
    finally:
        if user_id:
            delete_cached_parse_preview(user_id, fake_file_hash)
            sb.auth.admin.delete_user(user_id)
            print("Cleanup complete: temporary test user, trip, legs, and Redis key removed.")


if __name__ == "__main__":
    verify_live_persistence()
