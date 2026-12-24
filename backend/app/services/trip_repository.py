from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
from supabase import Client, create_client
from app.core.config import get_settings
from app.models.ticket import ExtractedLeg
from app.services.backup_routes import heal_stale_hotel_options
from app.services.booking_handoff import enrich_plan_with_handoffs
from app.services.fast_help_kit import enrich_plan_with_fast_help_kit
from app.services.rights_and_checklist import enrich_plan_with_guidance
from app.services.buffer_engine import evaluate_trip_buffers
from app.services.fingerprint import compute_leg_fingerprint, local_to_utc_iso


@lru_cache(maxsize=1)
def get_supabase_admin() -> Client:
    settings = get_settings()
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def create_trip(user_id: str, title: str, client: Client | None = None) -> dict[str, Any]:
    sb = client or get_supabase_admin()
    res = (
        sb.table("trips")
        .insert({"user_id": user_id, "title": title.strip()[:120], "overall_status": "GREEN"})
        .execute()
    )
    return res.data[0]


def list_user_trips(user_id: str, client: Client | None = None) -> list[dict[str, Any]]:
    sb = client or get_supabase_admin()
    res = (
        sb.table("trips")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at", desc=True)
        .execute()
    )
    return res.data or []


def delete_trip(
    user_id: str,
    trip_id: str,
    client: Client | None = None,
) -> dict[str, Any]:
    """
    Verify ownership and permanently remove a single trip plus its child recovery_plans
    and trip_legs. Strictly scoped by trip_id and user_id so no other trip is ever affected.
    """
    sb = client or get_supabase_admin()
    trip_res = (
        sb.table("trips")
        .select("id, title")
        .eq("id", trip_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not trip_res.data:
        raise PermissionError(f"Trip '{trip_id}' not found for user.")

    deleted_trip = trip_res.data[0]

    # Delete child rows explicitly so deletion succeeds regardless of DB ON DELETE CASCADE settings
    sb.table("recovery_plans").delete().eq("trip_id", trip_id).execute()
    sb.table("trip_legs").delete().eq("trip_id", trip_id).eq("user_id", user_id).execute()
    sb.table("trips").delete().eq("id", trip_id).eq("user_id", user_id).execute()

    return deleted_trip


def get_trip_with_legs(
    user_id: str, trip_id: str, client: Client | None = None
) -> dict[str, Any] | None:
    sb = client or get_supabase_admin()
    trip_res = (
        sb.table("trips")
        .select("*")
        .eq("id", trip_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not trip_res.data:
        return None

    legs_res = (
        sb.table("trip_legs")
        .select("*")
        .eq("trip_id", trip_id)
        .eq("user_id", user_id)
        .order("leg_order", desc=False)
        .execute()
    )
    plans_res = (
        sb.table("recovery_plans")
        .select("*")
        .eq("trip_id", trip_id)
        .eq("is_resolved", False)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )

    legs = legs_res.data or []
    evaluation = evaluate_trip_buffers(legs)
    eval_dict = evaluation.to_dict()
    active_plan = enrich_plan_with_handoffs(plans_res.data[0]) if plans_res.data else None
    active_plan = heal_stale_hotel_options(active_plan, legs, eval_dict)
    active_plan = enrich_plan_with_fast_help_kit(active_plan, legs, eval_dict)
    active_plan = enrich_plan_with_guidance(active_plan, legs, eval_dict)

    trip = trip_res.data[0]
    trip["legs"] = legs
    trip["active_recovery_plan"] = active_plan
    trip["evaluation"] = eval_dict
    return trip


def find_existing_fingerprints(
    user_id: str, trip_id: str, fingerprints: list[str], client: Client | None = None
) -> set[str]:
    """Check which candidate leg fingerprints already exist in this trip."""
    if not fingerprints:
        return set()
    sb = client or get_supabase_admin()
    res = (
        sb.table("trip_legs")
        .select("leg_fingerprint")
        .eq("user_id", user_id)
        .eq("trip_id", trip_id)
        .in_("leg_fingerprint", fingerprints)
        .execute()
    )
    return {row["leg_fingerprint"] for row in (res.data or [])}


def recalculate_and_persist_trip(
    user_id: str, trip_id: str, client: Client | None = None
) -> dict[str, Any]:
    """
    Re-sequence legs chronologically, run the UTC Domino Buffer Engine,
    persist updated buffers/statuses to Supabase, and return the refreshed trip.
    """
    sb = client or get_supabase_admin()
    trip_check = (
        sb.table("trips")
        .select("*")
        .eq("id", trip_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not trip_check.data:
        raise PermissionError(f"Trip '{trip_id}' not found for user.")

    legs_res = (
        sb.table("trip_legs")
        .select("*")
        .eq("trip_id", trip_id)
        .eq("user_id", user_id)
        .order("scheduled_dep_utc", desc=False)
        .execute()
    )
    legs = legs_res.data or []
    evaluation = evaluate_trip_buffers(legs)
    now_iso = datetime.now(timezone.utc).isoformat()

    for leg_eval in evaluation.legs:
        if not leg_eval.leg_id:
            continue
        sb.table("trip_legs").update(
            {
                "leg_order": leg_eval.leg_order,
                "estimated_arr_utc": leg_eval.estimated_arr_utc,
                "buffer_to_next_mins": leg_eval.buffer_to_next_mins,
                "leg_status": leg_eval.leg_status,
                "last_checked_at": now_iso,
            }
        ).eq("id", leg_eval.leg_id).eq("trip_id", trip_id).eq("user_id", user_id).execute()

    sb.table("trips").update(
        {
            "overall_status": evaluation.overall_status,
            "updated_at": now_iso,
        }
    ).eq("id", trip_id).eq("user_id", user_id).execute()

    refreshed = get_trip_with_legs(user_id=user_id, trip_id=trip_id, client=sb)
    assert refreshed is not None
    return refreshed


def upsert_trip_leg(
    user_id: str,
    trip_id: str,
    leg: ExtractedLeg,
    client: Client | None = None,
    recalculate: bool = True,
) -> dict[str, Any]:
    """
    Idempotently insert or update a confirmed travel leg using SHA-256 leg_fingerprint.
    Never stores passenger names or PNRs.
    """
    sb = client or get_supabase_admin()

    trip_check = (
        sb.table("trips")
        .select("id")
        .eq("id", trip_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not trip_check.data:
        raise PermissionError(f"Trip '{trip_id}' not found for user.")

    fingerprint = compute_leg_fingerprint(
        user_id=user_id,
        trip_id=trip_id,
        mode=leg.mode,
        service_number=leg.service_number,
        origin_code=leg.origin_code,
        departure_local=leg.departure_local,
    )
    dep_utc = local_to_utc_iso(leg.departure_local, leg.timezone)
    arr_utc = local_to_utc_iso(leg.arrival_local, leg.timezone)

    row = {
        "trip_id": trip_id,
        "user_id": user_id,
        "leg_order": 999,
        "leg_fingerprint": fingerprint,
        "mode": leg.mode,
        "carrier_name": leg.carrier_name[:80],
        "service_number": leg.service_number[:40],
        "origin_code": leg.origin_code[:20],
        "destination_code": leg.destination_code[:20],
        "scheduled_dep_utc": dep_utc,
        "scheduled_arr_utc": arr_utc,
        "estimated_arr_utc": arr_utc,
        "delay_minutes": 0,
        "fare_tier": (leg.fare_tier or "Standard")[:40],
        "support_email": leg.support_email[:120] if leg.support_email else None,
        "leg_status": "GREEN",
        "last_checked_at": datetime.now(timezone.utc).isoformat(),
    }

    upsert_res = sb.table("trip_legs").upsert(row, on_conflict="leg_fingerprint").execute()

    if recalculate:
        refreshed = recalculate_and_persist_trip(user_id=user_id, trip_id=trip_id, client=sb)
        return next(item for item in refreshed["legs"] if item["leg_fingerprint"] == fingerprint)

    return upsert_res.data[0]


def update_leg_delay(
    user_id: str,
    trip_id: str,
    leg_id: str,
    delay_minutes: int,
    client: Client | None = None,
) -> dict[str, Any]:
    """Update a leg's delay_minutes and immediately recalculate trip buffers and cascade statuses."""
    sb = client or get_supabase_admin()
    clamped_delay = max(0, int(delay_minutes))

    update_res = (
        sb.table("trip_legs")
        .update(
            {
                "delay_minutes": clamped_delay,
                "last_checked_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        .eq("id", leg_id)
        .eq("trip_id", trip_id)
        .eq("user_id", user_id)
        .execute()
    )
    if not update_res.data:
        raise PermissionError(f"Leg '{leg_id}' not found in trip '{trip_id}' for user.")

    return recalculate_and_persist_trip(user_id=user_id, trip_id=trip_id, client=sb)


def reset_trip_delays(
    user_id: str,
    trip_id: str,
    client: Client | None = None,
) -> dict[str, Any]:
    """
    Reset delay_minutes to 0 across all legs in a single trip, retire any active
    recovery plan for that trip, and recalculate buffers.
    """
    sb = client or get_supabase_admin()
    trip_check = (
        sb.table("trips")
        .select("id")
        .eq("id", trip_id)
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not trip_check.data:
        raise PermissionError(f"Trip '{trip_id}' not found for user.")

    sb.table("trip_legs").update(
        {
            "delay_minutes": 0,
            "last_checked_at": datetime.now(timezone.utc).isoformat(),
        }
    ).eq("trip_id", trip_id).eq("user_id", user_id).execute()

    sb.table("recovery_plans").update({"is_resolved": True}).eq(
        "trip_id", trip_id
    ).eq("is_resolved", False).execute()

    return recalculate_and_persist_trip(user_id=user_id, trip_id=trip_id, client=sb)