from typing import Any
from urllib.parse import quote_plus

# Verified official carrier self-service / manage-booking portals (no scraping, no PII in URLs)
CARRIER_MANAGE_PORTALS: dict[str, tuple[str, str]] = {
    "indigo": ("Open IndiGo Plan B", "https://www.goindigo.in/plan-b.html"),
    "air india": ("Open Air India Manage Booking", "https://www.airindia.com/in/en/manage.html"),
    "akasa air": ("Open Akasa Manage Booking", "https://www.akasaair.com/manage-booking"),
    "spicejet": ("Open SpiceJet Manage Booking", "https://www.spicejet.com/ManageBooking.aspx"),
}

# Verified carrier support emails used when updating a replaced transit leg in Supabase
CARRIER_VERIFIED_EMAILS: dict[str, str | None] = {
    "indigo": "customer.relations@goindigo.in",
    "akasa air": "info@akasaair.com",
    "spicejet": "custrelations@spicejet.com",
    "air india": None,  # Air India uses web portal / AI.g rather than a dedicated email
    "indian railways": None,
}

HUB_CITY_SLUGS: dict[str, str] = {
    "DEL": "delhi",
    "NDLS": "delhi",
    "JP": "jaipur",
    "COK": "kochi",
    "BLR": "bangalore",
    "BOM": "mumbai",
    "MAA": "chennai",
    "HYD": "hyderabad",
    "CCU": "kolkata",
    "AMD": "ahmedabad",
    "PNQ": "pune",
    "IDR": "indore",
}


def _base_hub(code: str) -> str:
    return str(code or "").strip().upper().split("-", 1)[0]


def get_verified_carrier_email(carrier_name: str) -> str | None:
    return CARRIER_VERIFIED_EMAILS.get(str(carrier_name or "").strip().lower())


def build_booking_handoff(
    *,
    mode: str,
    carrier_name: str,
    service_number: str,
    origin_code: str,
    destination_code: str,
    departure_local: str,
) -> dict[str, Any]:
    """
    Build the deepest legally safe action link and quick-copy summary for a recovery option.
    Never places passenger names, phone numbers, emails, or PNRs into any URL.
    """
    norm_mode = str(mode or "").strip().lower()
    carrier = str(carrier_name or "").strip()
    service = str(service_number or "").strip()
    origin = str(origin_code or "").strip().upper()
    dest = str(destination_code or "").strip().upper()
    origin_base = _base_hub(origin)
    dest_base = _base_hub(dest)

    dep_clean = str(departure_local or "").strip()
    date_part = dep_clean[:10] if len(dep_clean) >= 10 else dep_clean
    time_part = dep_clean[11:16] if len(dep_clean) >= 16 else ""
    route_label = f"{origin} -> {dest}"
    dep_display = f"{date_part} {time_part} IST".strip() if time_part else date_part

    manage_label: str | None = None
    manage_url: str | None = None
    handoff_note: str | None = None

    if norm_mode == "flight":
        query_parts = [f"One way flights from {origin_base} to {dest_base}"]
        if date_part:
            query_parts.append(f"on {date_part}")
        if carrier:
            query_parts.append(carrier)
        primary_url = (
            "https://www.google.com/travel/flights?q="
            + quote_plus(" ".join(query_parts))
        )
        primary_label = "Check Live Seat & Book"

        portal = CARRIER_MANAGE_PORTALS.get(carrier.lower())
        if portal:
            manage_label, manage_url = portal
        handoff_note = (
            "Opens pre-filled route & date. Check live seats or switch your existing ticket on the airline portal."
        )
        quick_copy_text = f"{carrier} {service} | {route_label} | {dep_display}".strip(" |")

    elif norm_mode == "bus":
        origin_slug = HUB_CITY_SLUGS.get(origin_base)
        dest_slug = HUB_CITY_SLUGS.get(dest_base)
        if origin_slug and dest_slug:
            primary_url = f"https://www.redbus.in/bus-tickets/{origin_slug}-to-{dest_slug}"
        else:
            primary_url = "https://www.redbus.in/"
        primary_label = "Check Live Seats on redBus"
        handoff_note = "Opens the live bus route page so you can pick an available seat directly."
        quick_copy_text = f"{carrier} {service} | {route_label} | {dep_display}".strip(" |")

    elif norm_mode == "train":
        primary_url = "https://www.irctc.co.in/nget/train-search"
        primary_label = "Open Official IRCTC Search"
        handoff_note = (
            "IRCTC requires your own login and CAPTCHA. Copy the train number and date below before signing in."
        )
        quick_copy_text = f"{carrier} {service} | {route_label} | {dep_display}".strip(" |")

    elif norm_mode == "hotel":
        city_name = HUB_CITY_SLUGS.get(origin_base, origin_base)
        primary_url = (
            "https://www.google.com/maps/search/?api=1&query="
            + quote_plus(f"{carrier} {city_name}")
        )
        primary_label = "Find Hotel Front Desk Contact"
        route_label = f"{origin} Late Check-In"
        handoff_note = (
            "Opens the hotel listing on Google Maps for front-desk phone & directions. Send the room-hold notice below, then update your trip."
        )
        quick_copy_text = (
            f"{carrier} ({service}) | Request Late Check-In Hold until {dep_display}"
        )

    else:
        primary_url = (
            "https://www.google.com/search?q="
            + quote_plus(f"{carrier} {service} support contact".strip())
        )
        primary_label = "Find Official Support Contact"
        quick_copy_text = f"{carrier} {service} | {route_label} | {dep_display}".strip(" |")

    return {
        "primary_label": primary_label,
        "primary_url": primary_url,
        "manage_booking_label": manage_label,
        "manage_booking_url": manage_url,
        "handoff_note": handoff_note,
        "route_label": route_label,
        "travel_date": date_part,
        "departure_display": dep_display,
        "quick_copy_text": quick_copy_text,
    }


def enrich_plan_with_handoffs(plan: dict[str, Any] | None) -> dict[str, Any] | None:
    """Always rebuild booking_handoff from current safe URL rules so stale saved plans auto-heal."""
    if not plan or not isinstance(plan, dict):
        return plan
    options = plan.get("backup_options")
    if not isinstance(options, list):
        return plan

    enriched_options = []
    for opt in options:
        if isinstance(opt, dict):
            updated = dict(opt)
            updated["booking_handoff"] = build_booking_handoff(
                mode=updated.get("mode", ""),
                carrier_name=updated.get("carrier_name", ""),
                service_number=updated.get("service_number", ""),
                origin_code=updated.get("origin_code", ""),
                destination_code=updated.get("destination_code", ""),
                departure_local=updated.get("departure_local", ""),
            )
            enriched_options.append(updated)
        else:
            enriched_options.append(opt)

    enriched_plan = dict(plan)
    enriched_plan["backup_options"] = enriched_options
    return enriched_plan