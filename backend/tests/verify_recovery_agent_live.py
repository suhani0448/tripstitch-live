import os
import sys
import uuid
from pathlib import Path

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "true"

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.alert_queue import clear_trip_alert_state, evaluate_and_dispatch_alert
from app.services.demo_trip import seed_demo_trip
from app.services.trip_repository import (
    get_supabase_admin,
    get_trip_with_legs,
    update_leg_delay,
)
from worker.app.tasks.recovery_worker import process_next_recovery_job


def verify_recovery_agent_live() -> None:
    sb = get_supabase_admin()
    temp_email = f"agent.live.{uuid.uuid4().hex[:8]}@tripstitch.local"
    test_queue_key = f"tripstitch:recovery_queue:agent_smoke:{uuid.uuid4().hex[:8]}"
    user_id: str | None = None
    trip_id: str | None = None

    try:
        # 1. Create temp user and seed the 3-leg Jaipur -> Delhi -> Kochi demo trip
        created = sb.auth.admin.create_user(
            {"email": temp_email, "password": "TempPassword!123", "email_confirm": True}
        )
        user_id = created.user.id
        trip = seed_demo_trip(user_id=user_id)
        trip_id = trip["id"]
        train_leg_id = trip["legs"][0]["id"]
        print(f"[1/4] Seeded 3-leg demo trip ({trip_id}) in Supabase.")

        # 2. Inject +135m fog delay and dispatch alert -> queues recovery job into Redis
        delayed = update_leg_delay(user_id=user_id, trip_id=trip_id, leg_id=train_leg_id, delay_minutes=135)
        eval_data = delayed["evaluation"]
        alert_res = evaluate_and_dispatch_alert(
            trip_id=trip_id,
            user_id=user_id,
            current_status=eval_data["overall_status"],
            impact_summary=eval_data["impact_summary"],
            triggered_by_leg_id=eval_data["triggered_by_leg_id"],
            trigger_source="live_agent_smoke",
            queue_key=test_queue_key,
        )
        assert alert_res.recovery_job_queued is True
        print("[2/4] Injected +135m fog delay -> RED cascade queued into Upstash Redis.")

        # 3. Run the LangGraph Recovery Worker to pop the job, run RAG + Groq, and save to Supabase
        outcome = process_next_recovery_job(queue_key=test_queue_key)
        assert outcome is not None and outcome.status == "completed", f"Unexpected worker outcome: {outcome}"
        assert outcome.backup_count == 3
        assert outcome.draft_count >= 1
        print(
            f"[3/4] LangGraph Recovery Worker completed -> plan_id={outcome.plan_id} | "
            f"backups={outcome.backup_count} | email_drafts={outcome.draft_count}"
        )

        # 4. Reload trip from Supabase and verify active_recovery_plan is attached and PII-safe
        reloaded = get_trip_with_legs(user_id=user_id, trip_id=trip_id)
        active_plan = reloaded["active_recovery_plan"]
        assert active_plan is not None
        assert active_plan["id"] == outcome.plan_id
        assert [b["service_number"] for b in active_plan["backup_options"]] == ["6E-512", "AI-467", "QP-1519"]

        print("[4/4] Verified persisted active_recovery_plan in Supabase:")
        print(f"      Summary: {active_plan['impact_summary']}")
        for idx, draft in enumerate(active_plan["email_drafts"], start=1):
            assert "[INSERT YOUR PNR HERE]" in draft["body"]
            print(
                f"      Draft #{idx}: To={draft['recipient_email']} | "
                f"Type={draft['draft_type']} | Grounded={draft['grounded_in_policy']} | "
                f"Cited={draft['cited_policy']} | Subject='{draft['subject']}'"
            )

        print("LIVE LANGGRAPH RECOVERY AGENT VERIFIED SUCCESSFULLY.")
    finally:
        if trip_id:
            clear_trip_alert_state(trip_id, user_id=user_id, queue_key=test_queue_key)
        if user_id:
            sb.auth.admin.delete_user(user_id)
            print("Cleanup complete: temporary user, trip, recovery plan, and Redis keys removed.")


if __name__ == "__main__":
    verify_recovery_agent_live()
