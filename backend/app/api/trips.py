from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.auth import AuthenticatedUser, get_current_user
from app.models.api_schemas import CreateTripRequest, ReportLegDelayRequest
from app.services.alert_queue import clear_user_alerts, evaluate_and_dispatch_alert
from app.services.cache import (
    attach_reported_delay_reasons,
    clear_reported_delay_reason,
    set_reported_delay_reason,
)
from app.services.demo_trip import seed_demo_trip
from app.services.recovery_repository import retire_active_recovery_plans
from app.services.rights_and_checklist import enrich_plan_with_guidance
from app.services.trip_repository import (
    create_trip,
    delete_trip,
    get_trip_with_legs,
    list_user_trips,
    recalculate_and_persist_trip,
    update_leg_delay,
)

router = APIRouter(prefix="/trips", tags=["Trips"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_trip_endpoint(
    payload: CreateTripRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    return create_trip(user_id=user.id, title=payload.title)


@router.post("/seed-demo", status_code=status.HTTP_201_CREATED)
def seed_demo_trip_endpoint(
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Create the pre-built Jaipur -> Delhi -> Kochi 3-leg demo trip in one click."""
    return seed_demo_trip(user_id=user.id)


@router.get("")
def list_trips_endpoint(
    user: AuthenticatedUser = Depends(get_current_user),
) -> list[dict[str, Any]]:
    return list_user_trips(user_id=user.id)


@router.get("/{trip_id}")
def get_trip_endpoint(
    trip_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    trip = get_trip_with_legs(user_id=user.id, trip_id=trip_id)
    if not trip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trip '{trip_id}' not found.",
        )

    legs = trip.get("legs") or []
    attach_reported_delay_reasons(trip_id, legs)

    if trip.get("active_recovery_plan") and any(
        isinstance(leg, dict) and leg.get("reported_delay_reason") for leg in legs
    ):
        trip["active_recovery_plan"] = enrich_plan_with_guidance(
            trip["active_recovery_plan"],
            legs=legs,
            evaluation=trip.get("evaluation"),
        )
    return trip


@router.delete("/{trip_id}")
def delete_trip_endpoint(
    trip_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Permanently delete a user-owned trip and its legs/plans."""
    try:
        deleted = delete_trip(user_id=user.id, trip_id=trip_id)
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    clear_user_alerts(user_id=user.id, trip_id=trip_id, reset_status=True)

    return {
        "status": "deleted",
        "deleted_trip_id": deleted["id"],
        "title": deleted.get("title"),
    }


@router.post("/{trip_id}/legs/{leg_id}/delay")
def report_leg_delay_endpoint(
    trip_id: str,
    leg_id: str,
    payload: ReportLegDelayRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Traveler-facing 'Report My Delay' endpoint:
    updates delay_minutes for one transit leg, records the reason in Redis (fail-open),
    retires any stale backup plan if the delay changed, recalculates UTC buffers,
    and dispatches a deduplicated alert tagged trigger_source='manual_report'.
    """
    trip = get_trip_with_legs(user_id=user.id, trip_id=trip_id)
    if not trip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trip '{trip_id}' not found.",
        )

    legs = trip.get("legs") or []
    target_leg = next((leg for leg in legs if str(leg.get("id")) == str(leg_id)), None)
    if not target_leg:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Stop '{leg_id}' not found in trip '{trip_id}'.",
        )

    if str(target_leg.get("mode", "")).strip().lower() == "hotel":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Delays can only be reported on flight, train, or bus stops—not hotel check-ins.",
        )

    previous_delay = max(0, int(target_leg.get("delay_minutes") or 0))
    delay_changed = payload.delay_minutes != previous_delay

    try:
        updated_trip = update_leg_delay(
            user_id=user.id,
            trip_id=trip_id,
            leg_id=leg_id,
            delay_minutes=payload.delay_minutes,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    if delay_changed:
        retire_active_recovery_plans(trip_id=trip_id)
        updated_trip["active_recovery_plan"] = None

    if payload.delay_minutes > 0:
        set_reported_delay_reason(trip_id, leg_id, payload.reason)
    else:
        clear_reported_delay_reason(trip_id, leg_id)

    updated_legs = updated_trip.get("legs") or []
    for leg in updated_legs:
        if str(leg.get("id")) == str(leg_id):
            if payload.delay_minutes > 0:
                leg["reported_delay_reason"] = payload.reason
            else:
                leg.pop("reported_delay_reason", None)
            break
    attach_reported_delay_reasons(trip_id, updated_legs)

    evaluation = updated_trip.get("evaluation") or {}
    summary = (
        f"{payload.reason} — {evaluation.get('impact_summary', '')}".strip(" —")
        if payload.delay_minutes > 0
        else evaluation.get("impact_summary", "Stop marked back on time.")
    )

    alert_result = evaluate_and_dispatch_alert(
        trip_id=trip_id,
        user_id=user.id,
        current_status=evaluation.get("overall_status", updated_trip["overall_status"]),
        impact_summary=summary,
        triggered_by_leg_id=evaluation.get("triggered_by_leg_id"),
        trigger_source="manual_report",
    )

    return {
        "trip": updated_trip,
        "leg_id": leg_id,
        "delay_minutes": payload.delay_minutes,
        "reason": payload.reason if payload.delay_minutes > 0 else "Marked back on time",
        "alert_result": alert_result.to_dict(),
    }


@router.post("/{trip_id}/recalculate")
def recalculate_trip_endpoint(
    trip_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Re-run the deterministic UTC Domino Buffer Engine and persist updated statuses."""
    try:
        return recalculate_and_persist_trip(user_id=user.id, trip_id=trip_id)
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc