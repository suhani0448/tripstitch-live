from typing import Any
from supabase import Client
from app.models.recovery import RecoveryPlanOutput
from app.services.trip_repository import get_supabase_admin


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

    # Retire any stale unresolved plan for this trip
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
    return saved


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
    return res.data[0] if res.data else None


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
        .execute()
    )
    return updated.data[0]
