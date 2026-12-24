from datetime import datetime, timezone
from typing import Any
from supabase import Client
from app.models.recovery import RecoveryPlanOutput
from app.services.backup_routes import heal_stale_hotel_options
from app.services.buffer_engine import evaluate_trip_buffers
from app.services.fast_help_kit import enrich_plan_with_fast_help_kit
from app.services.rights_and_checklist import enrich_plan_with_guidance
from app.services.booking_handoff import (
    enrich_plan_with_handoffs,
    get_verified_carrier_email,
)
from app.services.fingerprint import compute_leg_fingerprint, local_to_utc_iso
from app.services.trip_repository import (
    get_supabase_admin,
    get_trip_with_legs,
    recalculate_and_persist_trip,
)


def save_recovery_plan(
    trip_id: str,
    triggered_by_leg_id: str,
    plan: RecoveryPlanOutput,
    client: Client | None = None,
) -> dict[str, Any]:
    """
    Save a validated RecoveryPlanOutput into Supabase recovery_plans.
    Marks any older unresolved plans for the same trip as resolved first so
    each trip always has one clear active recovery plan.
    """
    sb = client or get_supabase_admin()

    sb.table("recovery_plans").update({"is_resolved": True}).eq(
        "trip_id", trip_id
    ).eq("is_resolved", False).execute()

    combined_summary = f"{plan.impact_summary} Recommended Action: {plan.recommended_action}"
    row = {
        "trip_id": trip_id,
        "triggered_by_leg_id": triggered_by_leg_id,
        "impact_summary": combined_summary,
        "backup_options": [opt.model_dump() for opt in plan.backup_options],
        "email_drafts": [draft.model_dump() for draft in plan.email_drafts],
        "is_resolved": False,
    }

    res = sb.table("recovery_plans").insert(row).execute()
    saved = res.data[0]
    saved["recommended_action"] = plan.recommended_action
    saved["policy_citations"] = [c.model_dump() for c in plan.policy_citations]
    saved["fallback_warnings"] = list(plan.fallback_warnings)
    return enrich_plan_with_handoffs(saved) or saved


def get_active_recovery_plan(
    user_id: str,
    trip_id: str,
    client: Client | None = None,
) -> dict[str, Any] | None:
    """Return the latest unresolved recovery plan for a user-owned trip."""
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

    res = (
        sb.table("recovery_plans")
        .select("*")
        .eq("trip_id", trip_id)
        .eq("is_resolved", False)
        .order("created_at", desc=True)
        .limit(1)
        .execute()
    )
    if not res.data:
        return None
    legs_res = (
        sb.table("trip_legs")
        .select("*")
        .eq("trip_id", trip_id)
        .eq("user_id", user_id)
        .order("leg_order", desc=False)
        .execute()
    )
    legs = legs_res.data or []
    eval_dict = evaluate_trip_buffers(legs).to_dict()
    active_plan = enrich_plan_with_handoffs(res.data[0])
    active_plan = heal_stale_hotel_options(active_plan, legs, eval_dict)
    active_plan = enrich_plan_with_fast_help_kit(active_plan, legs, eval_dict)
    return enrich_plan_with_guidance(active_plan, legs, eval_dict)


def resolve_recovery_plan(
    user_id: str,
    plan_id: str,
    client: Client | None = None,
) -> dict[str, Any]:
    """Mark a recovery plan resolved after verifying the user owns the parent trip."""
    sb = client or get_supabase_admin()
    plan_res = (
        sb.table("recovery_plans")
        .select("*")
        .eq("id", plan_id)
        .limit(1)
        .execute()
    )
    if not plan_res.data:
        raise PermissionError(f"Recovery plan '{plan_id}' not found.")

    plan = plan_res.data[0]
    trip_check = (
        sb.table("trips")
        .select("id")
        .eq("id", plan["trip_id"])
        .eq("user_id", user_id)
        .limit(1)
        .execute()
    )
    if not trip_check.data:
        raise PermissionError(f"Recovery plan '{plan_id}' not found for user.")

    updated = (
        sb.table("recovery_plans")
        .update({"is_resolved": True})
        .eq("id", plan_id)
        .eq("trip_id", plan["trip_id"])
        .execute()
    )
    return updated.data[0]


def _find_missed_leg_to_replace(
    trip: dict[str, Any],
    plan: dict[str, Any],
    selected_option: dict[str, Any],
) -> dict[str, Any] | None:
    """
    Identify the broken downstream stop that the chosen recovery option updates.
    Matches strictly by mode so transit backups only replace transit legs and
    hotel late check-in holds only update hotel legs.
    """
    legs = trip.get("legs") or []
    evaluation = trip.get("evaluation") or {}
    opt_mode = str(selected_option.get("mode", "")).strip().lower()
    opt_dest = str(selected_option.get("destination_code", "")).strip().upper()
    opt_service = str(selected_option.get("service_number", "")).strip().upper()

    # 1. Primary: exact target leg of the first RED connection matching this option's mode
    for conn in evaluation.get("connections") or []:
        if conn.get("status") == "RED":
            to_order = conn.get("to_leg_order")
            matched = next((leg for leg in legs if leg.get("leg_order") == to_order), None)
            if matched and str(matched.get("mode", "")).strip().lower() == opt_mode:
                return matched

    # 2. Hotel exact service fallback
    if opt_mode == "hotel":
        for leg in legs:
            if (
                str(leg.get("mode", "")).strip().lower() == "hotel"
                and str(leg.get("service_number", "")).strip().upper() == opt_service
            ):
                return leg

    # 3. General mode + destination fallback (never overwrite the upstream trigger leg)
    triggered_id = plan.get("triggered_by_leg_id")
    for leg in legs:
        if leg.get("id") == triggered_id:
            continue
        if (
            str(leg.get("mode", "")).strip().lower() == opt_mode
            and str(leg.get("destination_code", "")).strip().upper() == opt_dest
        ):
            return leg

    return None


def apply_backup_option_to_trip(
    user_id: str,
    trip_id: str,
    option_id: str,
    plan_id: str | None = None,
    client: Client | None = None,
) -> dict[str, Any]:
    """
    Server-verified 'I Booked This / Hotel Confirmed Late Check-In — Update My Trip' operation:
    looks up the chosen option from the active unresolved recovery plan for this specific trip,
    updates the target leg in Supabase, marks the plan resolved, and recalculates UTC buffers.
    """
    sb = client or get_supabase_admin()
    trip = get_trip_with_legs(user_id=user_id, trip_id=trip_id, client=sb)
    if not trip:
        raise PermissionError(f"Trip '{trip_id}' not found for user.")

    plan = trip.get("active_recovery_plan")
    if plan_id:
        if not plan or str(plan.get("id")) != str(plan_id):
            plan_res = (
                sb.table("recovery_plans")
                .select("*")
                .eq("id", plan_id)
                .eq("trip_id", trip_id)
                .eq("is_resolved", False)
                .limit(1)
                .execute()
            )
            plan = enrich_plan_with_handoffs(plan_res.data[0]) if plan_res.data else None

    plan = heal_stale_hotel_options(plan, trip.get("legs") or [], trip.get("evaluation"))

    if not plan or plan.get("is_resolved"):
        raise ValueError(
            "No active backup plan found for this trip (it may have already been applied or resolved)."
        )

    options = plan.get("backup_options") or []
    selected = next(
        (opt for opt in options if str(opt.get("option_id")) == str(option_id)),
        None,
    )
    if not selected:
        raise ValueError(f"Backup option '{option_id}' was not found in this backup plan.")

    if not selected.get("is_catalog_verified", True) or str(
        selected.get("service_number", "")
    ).upper() == "NEXT-AVAILABLE":
        raise ValueError(
            "This fallback option does not have a fixed schedule. Once you book a new ticket, upload it with Add a Ticket."
        )

    missed_leg = _find_missed_leg_to_replace(trip=trip, plan=plan, selected_option=selected)
    if not missed_leg:
        raise ValueError("Could not identify a disrupted stop to update on this trip.")

    replaced_summary = {
        "leg_id": missed_leg["id"],
        "mode": missed_leg["mode"],
        "carrier_name": missed_leg["carrier_name"],
        "service_number": missed_leg["service_number"],
        "origin_code": missed_leg["origin_code"],
        "destination_code": missed_leg["destination_code"],
        "scheduled_dep_utc": missed_leg["scheduled_dep_utc"],
    }

    opt_mode = str(selected["mode"]).strip().lower()
    dep_utc = local_to_utc_iso(selected["departure_local"], "Asia/Kolkata")
    arr_utc = local_to_utc_iso(selected["arrival_local"], "Asia/Kolkata")
    new_fingerprint = compute_leg_fingerprint(
        user_id=user_id,
        trip_id=trip_id,
        mode=opt_mode,
        service_number=selected["service_number"],
        origin_code=selected["origin_code"],
        departure_local=selected["departure_local"],
    )
    now_iso = datetime.now(timezone.utc).isoformat()

    next_support_email = (
        missed_leg.get("support_email")
        if opt_mode == "hotel"
        else get_verified_carrier_email(selected["carrier_name"])
    )

    sb.table("trip_legs").update(
        {
            "mode": opt_mode,
            "carrier_name": str(selected["carrier_name"])[:80],
            "service_number": str(selected["service_number"])[:40],
            "origin_code": str(selected["origin_code"])[:20],
            "destination_code": str(selected["destination_code"])[:20],
            "scheduled_dep_utc": dep_utc,
            "scheduled_arr_utc": arr_utc,
            "estimated_arr_utc": arr_utc,
            "delay_minutes": 0,
            "leg_fingerprint": new_fingerprint,
            "support_email": next_support_email,
            "last_checked_at": now_iso,
        }
    ).eq("id", missed_leg["id"]).eq("trip_id", trip_id).eq("user_id", user_id).execute()

    sb.table("recovery_plans").update({"is_resolved": True}).eq(
        "id", plan["id"]
    ).eq("trip_id", trip_id).execute()

    refreshed_trip = recalculate_and_persist_trip(
        user_id=user_id,
        trip_id=trip_id,
        client=sb,
    )

    return {
        "trip": refreshed_trip,
        "replaced_leg": replaced_summary,
        "applied_option": selected,
    }


def retire_active_recovery_plans(
    trip_id: str,
    client: Client | None = None,
) -> None:
    """Mark any unresolved recovery plans for a single trip as resolved when its delay changes."""
    sb = client or get_supabase_admin()
    sb.table("recovery_plans").update({"is_resolved": True}).eq(
        "trip_id", trip_id
    ).eq("is_resolved", False).execute()
