from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from app.core.auth import AuthenticatedUser, get_current_user
from app.models.api_schemas import CreateTripRequest
from app.services.demo_trip import seed_demo_trip
from app.services.trip_repository import (
    create_trip,
    get_trip_with_legs,
    list_user_trips,
    recalculate_and_persist_trip,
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
    return trip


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
