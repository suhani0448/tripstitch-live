import argparse
from dataclasses import asdict, dataclass
from pathlib import Path
import sys
import time
from typing import Any

ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT_DIR / "backend"
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from supabase import Client
from app.services.alert_queue import RECOVERY_QUEUE_KEY, pop_recovery_job
from app.services.recovery_repository import save_recovery_plan
from app.services.trip_repository import get_supabase_admin, get_trip_with_legs
from worker.app.agents.recovery_agent import run_recovery_agent


@dataclass(frozen=True)
class ProcessedRecoveryJob:
    trip_id: str
    user_id: str
    status: str
    plan_id: str | None
    backup_count: int
    draft_count: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def process_next_recovery_job(
    queue_key: str = RECOVERY_QUEUE_KEY,
    client: Client | None = None,
) -> ProcessedRecoveryJob | None:
    """
    Pop one recovery job from Upstash Redis, run the LangGraph Recovery Agent,
    and save the validated recovery plan into Supabase.
    Returns None if the queue is empty.
    """
    job = pop_recovery_job(queue_key=queue_key)
    if job is None:
        return None

    sb = client or get_supabase_admin()
    trip_id = str(job["trip_id"])
    user_id = str(job["user_id"])

    trip = get_trip_with_legs(user_id=user_id, trip_id=trip_id, client=sb)
    if not trip:
        return ProcessedRecoveryJob(
            trip_id=trip_id,
            user_id=user_id,
            status="skipped",
            plan_id=None,
            backup_count=0,
            draft_count=0,
            reason="Trip no longer exists.",
        )

    plan = run_recovery_agent(trip)
    if plan is None:
        return ProcessedRecoveryJob(
            trip_id=trip_id,
            user_id=user_id,
            status="skipped",
            plan_id=None,
            backup_count=0,
            draft_count=0,
            reason=f"Trip status is {trip.get('overall_status')} (no RED disruption).",
        )

    triggered_leg_id = (
        job.get("triggered_by_leg_id")
        or (trip.get("evaluation") or {}).get("triggered_by_leg_id")
        or trip["legs"][0]["id"]
    )
    saved = save_recovery_plan(
        trip_id=trip_id,
        triggered_by_leg_id=str(triggered_leg_id),
        plan=plan,
        client=sb,
    )

    return ProcessedRecoveryJob(
        trip_id=trip_id,
        user_id=user_id,
        status="completed",
        plan_id=str(saved["id"]),
        backup_count=len(plan.backup_options),
        draft_count=len(plan.email_drafts),
        reason="Recovery plan generated and persisted.",
    )


def drain_recovery_queue(
    queue_key: str = RECOVERY_QUEUE_KEY,
    max_jobs: int = 20,
    client: Client | None = None,
) -> list[ProcessedRecoveryJob]:
    """Process all currently queued recovery jobs up to max_jobs."""
    results: list[ProcessedRecoveryJob] = []
    for _ in range(max_jobs):
        outcome = process_next_recovery_job(queue_key=queue_key, client=client)
        if outcome is None:
            break
        results.append(outcome)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="TripStitch Live LangGraph Recovery Queue Worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Drain currently queued recovery jobs once and exit.",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=5,
        help="Polling interval in seconds when running continuously (default: 5s).",
    )
    args = parser.parse_args()

    if args.once:
        outcomes = drain_recovery_queue()
        print(f"[RecoveryWorker] Processed {len(outcomes)} job(s).")
        for item in outcomes:
            print(
                f" - trip={item.trip_id} | status={item.status} | "
                f"plan_id={item.plan_id} | backups={item.backup_count} | drafts={item.draft_count}"
            )
        return

    print(f"[RecoveryWorker] Listening on {RECOVERY_QUEUE_KEY} every {args.interval}s (Ctrl+C to stop)...")
    try:
        while True:
            outcome = process_next_recovery_job()
            if outcome is not None:
                print(
                    f"[RecoveryWorker] trip={outcome.trip_id} -> {outcome.status} "
                    f"(plan={outcome.plan_id}, backups={outcome.backup_count}, drafts={outcome.draft_count})"
                )
            else:
                time.sleep(max(1, args.interval))
    except KeyboardInterrupt:
        print("\n[RecoveryWorker] Stopped cleanly.")


if __name__ == "__main__":
    main()
