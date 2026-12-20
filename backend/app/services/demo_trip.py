from typing import Any
from supabase import Client
from app.models.ticket import ExtractedLeg
from app.services.trip_repository import (
    create_trip,
    recalculate_and_persist_trip,
    upsert_trip_leg,
)

DEMO_TRIP_TITLE = "Jaipur -> Delhi -> Kochi (Demo Trip)"


def build_demo_legs() -> list[ExtractedLeg]:
    """Return the signature 3-leg synthetic journey with zero PII."""
    return [
        ExtractedLeg(
            mode="train",
            carrier_name="Indian Railways",
            service_number="12015",
            origin_code="JP",
            destination_code="NDLS",
            departure_local="2026-12-20T06:00",
            arrival_local="2026-12-20T10:30",
            timezone="Asia/Kolkata",
            fare_tier="AC Chair Car (CC)",
            support_email="care@irctc.co.in",
            checkin_cutoff_mins=20,
        ),
        ExtractedLeg(
            mode="flight",
            carrier_name="IndiGo",
            service_number="6E-204",
            origin_code="DEL-T1",
            destination_code="COK",
            departure_local="2026-12-20T14:00",
            arrival_local="2026-12-20T17:15",
            timezone="Asia/Kolkata",
            fare_tier="Saver Fare",
            support_email="customer.relations@goindigo.in",
            checkin_cutoff_mins=60,
        ),
        ExtractedLeg(
            mode="hotel",
            carrier_name="Kochi Transit Hotel",
            service_number="HTL-COK-DELUXE",
            origin_code="COK",
            destination_code="COK",
            departure_local="2026-12-20T20:00",
            arrival_local="2026-12-21T11:00",
            timezone="Asia/Kolkata",
            fare_tier="Prepaid Room Only",
            support_email="frontdesk@kochitransithotel.example.com",
            checkin_cutoff_mins=0,
        ),
    ]


def seed_demo_trip(
    user_id: str,
    title: str = DEMO_TRIP_TITLE,
    client: Client | None = None,
) -> dict[str, Any]:
    """Create a fresh 3-leg demo trip for this user and compute its UTC buffers."""
    trip = create_trip(user_id=user_id, title=title, client=client)
    trip_id = trip["id"]

    for leg in build_demo_legs():
        upsert_trip_leg(
            user_id=user_id,
            trip_id=trip_id,
            leg=leg,
            client=client,
            recalculate=False,
        )

    return recalculate_and_persist_trip(user_id=user_id, trip_id=trip_id, client=client)
