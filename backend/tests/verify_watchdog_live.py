import sys
import uuid
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.models.ticket import ExtractedLeg
from app.services.alert_queue import (
    clear_trip_alert_state,
    get_user_alerts,
    pop_recovery_job,
)
from app.services.trip_repository import (
    create_trip,
    get_supabase_admin,
    recalculate_and_persist_trip,
    update_leg_delay,
    upsert_trip_leg,
)
from app.services.weather_service import WeatherAssessment
from worker.app.tasks.watchdog import run_watchdog_cycle


def _deterministic_clear_weather(code: str) -> WeatherAssessment:
    return WeatherAssessment(
        hub_code=code,
        city_name=code,
        weather_code=0,
        condition_label="Clear Sky (Test Stub)",
        temperature_c=20.0,
        precipitation_mm=0.0,
        wind_speed_kmh=5.0,
        risk_level="NONE",
        estimated_delay_mins=0,
        source="test_stub",
        cache_hit=False,
        observed_at_utc="2026-12-20T05:00:00+00:00",
    )


def verify_watchdog_live() -> None:
    sb = get_supabase_admin()
    temp_email = f"watchdog.smoke.{uuid.uuid4().hex[:8]}@tripstitch.local"
    test_queue_key = f"tripstitch:recovery_queue:smoke:{uuid.uuid4().hex[:8]}"
    user_id: str | None = None
    trip_id: str | None = None

    try:
        # 1. Create temp user and a 3-leg Jaipur -> Delhi -> Kochi trip
        created = sb.auth.admin.create_user(
            {"email": temp_email, "password": "TempPassword!123", "email_confirm": True}
        )
        user_id = created.user.id
        trip = create_trip(user_id, "Watchdog Live Verification Trip")
        trip_id = trip["id"]

        legs = [
            ExtractedLeg(
                mode="train",
                carrier_name="Indian Railways",
                service_number="12015",
                origin_code="JP",
                destination_code="NDLS",
                departure_local="2026-12-20T06:00",
                arrival_local="2026-12-20T10:30",
            ),
            ExtractedLeg(
                mode="flight",
                carrier_name="IndiGo",
                service_number="6E-204",
                origin_code="DEL-T1",
                destination_code="COK",
                departure_local="2026-12-20T14:00",
                arrival_local="2026-12-20T17:15",
            ),
            ExtractedLeg(
                mode="hotel",
                carrier_name="Kochi Transit Hotel",
                service_number="HTL-COK-DELUXE",
                origin_code="COK",
                destination_code="COK",
                departure_local="2026-12-20T20:00",
                arrival_local="2026-12-21T11:00",
            ),
        ]
        for leg in legs:
            upsert_trip_leg(user_id, trip_id, leg, recalculate=False)
        refreshed = recalculate_and_persist_trip(user_id, trip_id)
        train_leg_id = refreshed["legs"][0]["id"]
        print(f"[1/5] Created healthy 3-leg trip ({trip_id}) in Supabase.")

        # 2. Sweep #1 (GREEN): zero alerts, zero recovery jobs
        s1 = run_watchdog_cycle(
            trip_id=trip_id,
            weather_fetcher=_deterministic_clear_weather,
            queue_key=test_queue_key,
        )
        assert s1.trips_checked == 1
        assert s1.alerts_dispatched == 0
        assert s1.recovery_jobs_queued == 0
        print("[2/5] Watchdog Sweep #1 (GREEN): 0 alerts, 0 recovery jobs.")

        # 3. Inject 135m train delay -> Sweep #2 (GREEN -> RED): 1 alert + 1 recovery job
        update_leg_delay(user_id, trip_id, train_leg_id, 135)
        s2 = run_watchdog_cycle(
            trip_id=trip_id,
            weather_fetcher=_deterministic_clear_weather,
            queue_key=test_queue_key,
        )
        assert s2.alerts_dispatched == 1
        assert s2.recovery_jobs_queued == 1
        assert len(get_user_alerts(user_id)) == 1
        print("[3/5] Watchdog Sweep #2 (GREEN -> RED): 1 alert dispatched + 1 recovery job queued in Upstash Redis.")

        # 4. Sweep #3 while still RED -> MUST suppress duplicate alert & skip re-queuing
        s3 = run_watchdog_cycle(
            trip_id=trip_id,
            weather_fetcher=_deterministic_clear_weather,
            queue_key=test_queue_key,
        )
        assert s3.alerts_dispatched == 0
        assert s3.alerts_suppressed == 1
        assert s3.recovery_jobs_queued == 0

        queued_job = pop_recovery_job(queue_key=test_queue_key)
        assert queued_job is not None
        assert queued_job["trip_id"] == trip_id
        assert queued_job["triggered_by_leg_id"] == train_leg_id
        assert pop_recovery_job(queue_key=test_queue_key) is None
        print("[4/5] Watchdog Sweep #3 (RED -> RED): duplicate suppressed; verified single FIFO recovery job payload.")

        # 5. Reset delay to 0 -> Sweep #4 (RED -> GREEN): status recovers cleanly
        update_leg_delay(user_id, trip_id, train_leg_id, 0)
        s4 = run_watchdog_cycle(
            trip_id=trip_id,
            weather_fetcher=_deterministic_clear_weather,
            queue_key=test_queue_key,
        )
        assert s4.trip_results[0].alert_result.status_recovered is True
        assert s4.alerts_dispatched == 0
        print("[5/5] Watchdog Sweep #4 (RED -> GREEN): status recovered and Redis state reset cleanly.")
        print("LIVE WATCHDOG & ALERT DEDUPLICATION VERIFIED SUCCESSFULLY.")
    finally:
        if trip_id:
            clear_trip_alert_state(trip_id, user_id=user_id, queue_key=test_queue_key)
        if user_id:
            sb.auth.admin.delete_user(user_id)
            print("Cleanup complete: temporary auth user, trip, legs, and Redis alert keys removed.")


if __name__ == "__main__":
    verify_watchdog_live()
