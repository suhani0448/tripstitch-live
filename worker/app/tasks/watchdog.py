import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import sys
import time
from typing import Any, Callable

ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from supabase import Client
from app.services.alert_queue import (
    RECOVERY_QUEUE_KEY,
    AlertDispatchResult,
    evaluate_and_dispatch_alert,
)
from app.services.trip_repository import (
    get_supabase_admin,
    recalculate_and_persist_trip,
)
from app.services.weather_service import WeatherAssessment, fetch_hub_weather

WeatherFetcher = Callable[[str], WeatherAssessment]


@dataclass(frozen=True)
class TripWatchdogResult:
    trip_id: str
    user_id: str
    overall_status: str
    weather_delays_applied: int
    alert_result: AlertDispatchResult


@dataclass(frozen=True)
class WatchdogSweepSummary:
    checked_at_utc: str
    trips_checked: int
    weather_delays_applied: int
    alerts_dispatched: int
    alerts_suppressed: int
    recovery_jobs_queued: int
    trip_results: list[TripWatchdogResult]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def check_single_trip(
    trip_id: str,
    user_id: str,
    sb: Client,
    weather_fetcher: WeatherFetcher = fetch_hub_weather,
    queue_key: str = RECOVERY_QUEUE_KEY,
) -> TripWatchdogResult:
    """
    Evaluate weather risk across a trip's active transit legs, persist any
    newly elevated delays without erasing larger manual/simulated delays,
    recalculate UTC domino buffers, and run the anti-spam alert state machine.
    """
    legs_res = (
        sb.table("trip_legs")
        .select("*")
        .eq("trip_id", trip_id)
        .eq("user_id", user_id)
        .order("leg_order", desc=False)
        .execute()
    )
    legs = legs_res.data or []
    weather_delays_applied = 0
    now_iso = datetime.now(timezone.utc).isoformat()

    for leg in legs:
        # Hotels do not depart late due to weather; only monitor transit legs
        if str(leg.get("mode", "")).lower() == "hotel":
            continue

        origin_weather = weather_fetcher(leg["origin_code"])
        dest_weather = weather_fetcher(leg["destination_code"])
        weather_delay = max(
            origin_weather.estimated_delay_mins,
            dest_weather.estimated_delay_mins,
        )

        existing_delay = max(0, int(leg.get("delay_minutes") or 0))
        # Preserve larger existing delays (e.g., simulator or operator feed)
        if weather_delay > existing_delay:
            sb.table("trip_legs").update(
                {
                    "delay_minutes": weather_delay,
                    "last_checked_at": now_iso,
                }
            ).eq("id", leg["id"]).eq("user_id", user_id).execute()
            weather_delays_applied += 1

    refreshed = recalculate_and_persist_trip(user_id=user_id, trip_id=trip_id, client=sb)
    evaluation = refreshed["evaluation"]

    alert_result = evaluate_and_dispatch_alert(
        trip_id=trip_id,
        user_id=user_id,
        current_status=evaluation["overall_status"],
        impact_summary=evaluation["impact_summary"],
        triggered_by_leg_id=evaluation["triggered_by_leg_id"],
        trigger_source="watchdog",
        queue_key=queue_key,
    )

    return TripWatchdogResult(
        trip_id=trip_id,
        user_id=user_id,
        overall_status=evaluation["overall_status"],
        weather_delays_applied=weather_delays_applied,
        alert_result=alert_result,
    )


def run_watchdog_cycle(
    trip_id: str | None = None,
    client: Client | None = None,
    weather_fetcher: WeatherFetcher = fetch_hub_weather,
    queue_key: str = RECOVERY_QUEUE_KEY,
) -> WatchdogSweepSummary:
    """Run one complete background monitoring sweep across all trips (or a targeted trip)."""
    sb = client or get_supabase_admin()
    query = sb.table("trips").select("id, user_id")
    if trip_id:
        query = query.eq("id", trip_id)

    trips = query.execute().data or []

    results: list[TripWatchdogResult] = []
    total_weather_delays = 0
    total_alerts_dispatched = 0
    total_alerts_suppressed = 0
    total_recovery_queued = 0

    for trip in trips:
        res = check_single_trip(
            trip_id=trip["id"],
            user_id=trip["user_id"],
            sb=sb,
            weather_fetcher=weather_fetcher,
            queue_key=queue_key,
        )
        results.append(res)
        total_weather_delays += res.weather_delays_applied
        if res.alert_result.alert_dispatched:
            total_alerts_dispatched += 1
        if res.alert_result.suppressed_duplicate:
            total_alerts_suppressed += 1
        if res.alert_result.recovery_job_queued:
            total_recovery_queued += 1

    return WatchdogSweepSummary(
        checked_at_utc=datetime.now(timezone.utc).isoformat(),
        trips_checked=len(results),
        weather_delays_applied=total_weather_delays,
        alerts_dispatched=total_alerts_dispatched,
        alerts_suppressed=total_alerts_suppressed,
        recovery_jobs_queued=total_recovery_queued,
        trip_results=results,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="TripStitch Live Background Watchdog Worker")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single monitoring sweep and exit.",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=900,
        help="Polling interval in seconds when running continuously (default: 900s / 15m).",
    )
    parser.add_argument(
        "--trip-id",
        type=str,
        default=None,
        help="Optional single trip UUID to inspect.",
    )
    args = parser.parse_args()

    if args.once:
        summary = run_watchdog_cycle(trip_id=args.trip_id)
        print(
            f"[Watchdog] Checked {summary.trips_checked} trip(s) | "
            f"weather_delays={summary.weather_delays_applied} | "
            f"alerts={summary.alerts_dispatched} | "
            f"suppressed={summary.alerts_suppressed} | "
            f"recovery_queued={summary.recovery_jobs_queued}"
        )
        return

    print(f"[Watchdog] Starting continuous loop every {args.interval}s (Ctrl+C to stop)...")
    try:
        while True:
            summary = run_watchdog_cycle(trip_id=args.trip_id)
            print(
                f"[{summary.checked_at_utc}] Checked {summary.trips_checked} trip(s) | "
                f"alerts={summary.alerts_dispatched} | suppressed={summary.alerts_suppressed} | "
                f"recovery_queued={summary.recovery_jobs_queued}"
            )
            time.sleep(max(5, args.interval))
    except KeyboardInterrupt:
        print("\n[Watchdog] Stopped cleanly.")


if __name__ == "__main__":
    main()
