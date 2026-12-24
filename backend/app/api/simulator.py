from typing import Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.core.auth import AuthenticatedUser, get_current_user
from app.models.api_schemas import InjectDelayRequest, ResetSimulatorRequest
from app.services.alert_queue import (
    clear_user_alerts,
    evaluate_and_dispatch_alert,
    get_user_alerts,
)
from app.services.cache import clear_reported_delay_reason
from app.services.trip_repository import (
    get_trip_with_legs,
    reset_trip_delays,
    update_leg_delay,
)
from app.services.weather_service import fetch_hub_weather

simulator_router = APIRouter(prefix="/simulator", tags=["Simulator"])
alerts_router = APIRouter(prefix="/alerts", tags=["Alerts"])


@simulator_router.post("/inject-delay")
def inject_delay_endpoint(
    payload: InjectDelayRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """
    One-click delay injector for demos and testing:
    updates delay_minutes, recalculates UTC domino buffers, dispatches a
    deduplicated alert, and queues an AI recovery job when the trip enters RED.
    """
    trip = get_trip_with_legs(user_id=user.id, trip_id=payload.trip_id)
    if not trip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trip '{payload.trip_id}' not found.",
        )

    legs = trip.get("legs") or []
    if not legs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot inject delay because this trip has no legs yet.",
        )

    target_leg_id = payload.leg_id or legs[0]["id"]

    try:
        updated_trip = update_leg_delay(
            user_id=user.id,
            trip_id=payload.trip_id,
            leg_id=target_leg_id,
            delay_minutes=payload.delay_minutes,
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    evaluation = updated_trip["evaluation"]
    alert_result = evaluate_and_dispatch_alert(
        trip_id=payload.trip_id,
        user_id=user.id,
        current_status=evaluation["overall_status"],
        impact_summary=f"{payload.reason} — {evaluation['impact_summary']}",
        triggered_by_leg_id=evaluation["triggered_by_leg_id"],
        trigger_source="simulator",
    )

    return {
        "trip": updated_trip,
        "injected_leg_id": target_leg_id,
        "delay_minutes": payload.delay_minutes,
        "reason": payload.reason,
        "alert_result": alert_result.to_dict(),
    }


@simulator_router.post("/reset")
def reset_simulator_endpoint(
    payload: ResetSimulatorRequest,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Reset all leg delays in a trip back to 0 and restore alert state to GREEN."""
    try:
        updated_trip = reset_trip_delays(user_id=user.id, trip_id=payload.trip_id)
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    for leg in updated_trip.get("legs") or []:
        if isinstance(leg, dict) and leg.get("id"):
            clear_reported_delay_reason(payload.trip_id, str(leg["id"]))
            leg.pop("reported_delay_reason", None)

    evaluation = updated_trip["evaluation"]
    alert_result = evaluate_and_dispatch_alert(
        trip_id=payload.trip_id,
        user_id=user.id,
        current_status=evaluation["overall_status"],
        impact_summary=evaluation["impact_summary"],
        triggered_by_leg_id=evaluation["triggered_by_leg_id"],
        trigger_source="simulator_reset",
    )

    return {
        "trip": updated_trip,
        "alert_result": alert_result.to_dict(),
    }


@simulator_router.get("/weather/{location_code}")
def hub_weather_endpoint(
    location_code: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Return live cached Open-Meteo weather risk for a station or airport code."""
    return fetch_hub_weather(location_code).to_dict()


@alerts_router.get("")
def list_alerts_endpoint(
    limit: int = Query(default=10, ge=1, le=50),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Return recent deduplicated disruption notifications for the signed-in user."""
    alerts = get_user_alerts(user_id=user.id, limit=limit)
    return {"alerts": alerts, "count": len(alerts)}


@alerts_router.delete("")
def clear_alerts_endpoint(
    trip_id: str | None = Query(default=None),
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Clear stored alerts for a single trip or all trips belonging to the signed-in user."""
    removed = clear_user_alerts(user_id=user.id, trip_id=trip_id, reset_status=False)
    return {
        "status": "cleared",
        "trip_id": trip_id,
        "removed_count": removed,
    }
