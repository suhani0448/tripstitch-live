from pathlib import Path
import sys
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.auth import AuthenticatedUser, get_current_user
from app.services.llm_client import LLMClientError
from app.services.recovery_repository import (
    get_active_recovery_plan,
    resolve_recovery_plan,
    save_recovery_plan,
)
from app.services.trip_repository import get_trip_with_legs

# Ensure project root is on sys.path so FastAPI can import the shared worker agent cleanly
ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from worker.app.agents.recovery_agent import run_recovery_agent

router = APIRouter(tags=["Recovery"])


@router.post("/trips/{trip_id}/recover")
def trigger_recovery_endpoint(
    trip_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Run the 4-node LangGraph Recovery Agent on demand for a RED trip,
    save the grounded plan to Supabase, and return it to the UI.
    """
    trip = get_trip_with_legs(user_id=user.id, trip_id=trip_id)
    if not trip:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Trip '{trip_id}' not found.",
        )

    if trip.get("overall_status") != "RED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Trip status is '{trip.get('overall_status')}'. "
                "Recovery plans are only generated for RED disruptions."
            ),
        )

    try:
        plan = run_recovery_agent(trip)
    except LLMClientError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"AI recovery service error: {exc}",
        ) from exc

    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No broken RED connection found to recover.",
        )

    triggered_leg_id = (
        (trip.get("evaluation") or {}).get("triggered_by_leg_id")
        or trip["legs"][0]["id"]
    )
    saved = save_recovery_plan(
        trip_id=trip_id,
        triggered_by_leg_id=str(triggered_leg_id),
        plan=plan,
    )
    return {
        "trip_id": trip_id,
        "recovery_plan": saved,
    }


@router.get("/trips/{trip_id}/recovery")
def get_recovery_plan_endpoint(
    trip_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Return the active unresolved recovery plan for a trip (or null if none)."""
    try:
        plan = get_active_recovery_plan(user_id=user.id, trip_id=trip_id)
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return {
        "trip_id": trip_id,
        "active_recovery_plan": plan,
    }


@router.post("/recovery/{plan_id}/resolve")
def resolve_recovery_plan_endpoint(
    plan_id: str,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    """Mark a recovery plan resolved after the traveler finishes rebooking."""
    try:
        resolved = resolve_recovery_plan(user_id=user.id, plan_id=plan_id)
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    return {
        "status": "resolved",
        "recovery_plan": resolved,
    }
