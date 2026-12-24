from typing import Any
from urllib.parse import quote, quote_plus
from app.services.booking_handoff import HUB_CITY_SLUGS

# Verified official self-service portals, WhatsApp bots, and 24x7 phone helplines (India)
CARRIER_SUPPORT_CHANNELS: dict[str, dict[str, Any]] = {
    "indigo": {
        "portal_label": "Open IndiGo Plan B",
        "portal_url": "https://www.goindigo.in/plan-b.html",
        "portal_note": "Fastest way to switch flights or claim a refund when delayed 2+ hours.",
        "whatsapp_bot": "IndiGo 6Eskai",
        "whatsapp_number": "917065145858",
        "whatsapp_display": "+91 70651 45858",
        "helpline_label": "Call IndiGo Support",
        "helpline_display": "+91 124 617 3838",
        "tel_href": "tel:+911246173838",
    },
    "air india": {
        "portal_label": "Open Air India Manage Booking",
        "portal_url": "https://www.airindia.com/in/en/manage.html",
        "portal_note": "Air India routes changes through its Manage Booking portal and AI.g chat rather than email.",
        "whatsapp_bot": "Air India AI.g",
        "whatsapp_number": "919667034444",
        "whatsapp_display": "+91 96670 34444",
        "helpline_label": "Call Air India 24x7",
        "helpline_display": "+91 116 932 9333",
        "tel_href": "tel:+911169329333",
    },
    "akasa air": {
        "portal_label": "Open Akasa Manage Booking",
        "portal_url": "https://www.akasaair.com/manage-booking",
        "portal_note": "Manage your flight online or call Akasa Care 24x7 for immediate rebooking.",
        "whatsapp_bot": None,
        "whatsapp_number": None,
        "whatsapp_display": None,
        "helpline_label": "Call Akasa Care 24x7",
        "helpline_display": "+91 9606 11 21 31",
        "tel_href": "tel:+919606112131",
    },
    "spicejet": {
        "portal_label": "Open SpiceJet Manage Booking",
        "portal_url": "https://www.spicejet.com/ManageBooking.aspx",
        "portal_note": "Use Manage Booking to check alternate departures or rebooking fees.",
        "whatsapp_bot": None,
        "whatsapp_number": None,
        "whatsapp_display": None,
        "helpline_label": None,
        "helpline_display": None,
        "tel_href": None,
    },
    "indian railways": {
        "portal_label": "Open RailMadad Portal",
        "portal_url": "https://railmadad.indianrailways.gov.in/",
        "portal_note": "File in-journey assistance or delay/TDR support directly against your PNR.",
        "whatsapp_bot": None,
        "whatsapp_number": None,
        "whatsapp_display": None,
        "helpline_label": "Call Railway Helpline 139",
        "helpline_display": "139",
        "tel_href": "tel:139",
    },
}


def _base_hub(code: str) -> str:
    return str(code or "").strip().upper().split("-", 1)[0]


def _format_local_short(local_ts: str) -> str:
    cleaned = str(local_ts or "").strip()
    if len(cleaned) >= 16:
        return f"{cleaned[11:16]} IST ({cleaned[:10]})"
    return cleaned


def _resolve_channel_directory(
    *,
    mode: str,
    carrier_name: str,
    origin_code: str,
) -> dict[str, Any]:
    norm_carrier = str(carrier_name or "").strip().lower()
    norm_mode = str(mode or "").strip().lower()

    if norm_carrier in CARRIER_SUPPORT_CHANNELS:
        return dict(CARRIER_SUPPORT_CHANNELS[norm_carrier])

    if norm_mode == "hotel":
        city_name = HUB_CITY_SLUGS.get(_base_hub(origin_code), _base_hub(origin_code))
        return {
            "portal_label": "Find Hotel Front Desk Contact",
            "portal_url": "https://www.google.com/maps/search/?api=1&query="
            + quote_plus(f"{carrier_name} {city_name}".strip()),
            "portal_note": "Opens Google Maps for the front-desk phone number and late-night arrival directions.",
            "whatsapp_bot": "Hotel Front Desk",
            "whatsapp_number": None,
            "whatsapp_display": None,
            "helpline_label": None,
            "helpline_display": None,
            "tel_href": None,
        }

    if norm_mode == "train":
        return dict(CARRIER_SUPPORT_CHANNELS["indian railways"])

    if norm_mode == "bus":
        return {
            "portal_label": "Open redBus Self-Help",
            "portal_url": "https://www.redbus.in/info/redcare",
            "portal_note": "Check operator contact details, rescheduling options, or refund rules.",
            "whatsapp_bot": "Bus Operator / Support",
            "whatsapp_number": None,
            "whatsapp_display": None,
            "helpline_label": None,
            "helpline_display": None,
            "tel_href": None,
        }

    return {
        "portal_label": f"Find {carrier_name} Support Portal".strip(),
        "portal_url": "https://www.google.com/search?q="
        + quote_plus(f"{carrier_name} manage booking customer care".strip()),
        "portal_note": "Look up the official self-service rebooking portal before calling.",
        "whatsapp_bot": f"{carrier_name} Chat".strip(),
        "whatsapp_number": None,
        "whatsapp_display": None,
        "helpline_label": None,
        "helpline_display": None,
        "tel_href": None,
    }


def _find_upstream_context(
    target_leg: dict[str, Any] | None,
    legs: list[dict[str, Any]],
) -> dict[str, Any] | None:
    if not target_leg or not legs:
        return None
    target_order = int(target_leg.get("leg_order") or 0)
    prev_legs = [
        leg for leg in legs if int(leg.get("leg_order") or 0) < target_order
    ]
    if not prev_legs:
        return None
    # Prefer the delayed upstream leg if one exists; otherwise the immediate previous leg
    delayed = [leg for leg in prev_legs if int(leg.get("delay_minutes") or 0) > 0]
    return delayed[-1] if delayed else prev_legs[-1]


def _pick_primary_backup(
    mode: str,
    backup_options: list[dict[str, Any]],
) -> dict[str, Any] | None:
    norm_mode = str(mode or "").strip().lower()
    for opt in backup_options:
        if not isinstance(opt, dict):
            continue
        if str(opt.get("mode", "")).strip().lower() == norm_mode:
            return opt
    return backup_options[0] if backup_options and norm_mode != "hotel" else None


def _build_item_for_target(
    *,
    draft: dict[str, Any] | None,
    target_leg: dict[str, Any] | None,
    legs: list[dict[str, Any]],
    backup_options: list[dict[str, Any]],
) -> dict[str, Any]:
    service = str(
        (draft or {}).get("target_leg_service")
        or (target_leg or {}).get("service_number")
        or "TRIP-STOP"
    ).strip()
    carrier = str(
        (target_leg or {}).get("carrier_name")
        or (draft or {}).get("recipient_name")
        or "Carrier"
    ).strip()
    recipient_name = str(
        (draft or {}).get("recipient_name") or f"{carrier} Support"
    ).strip()
    mode = str((target_leg or {}).get("mode") or "flight").strip().lower()
    if (draft or {}).get("draft_type") == "late_checkin_notice":
        mode = "hotel"

    origin_code = str((target_leg or {}).get("origin_code") or "").strip().upper()
    dest_code = str((target_leg or {}).get("destination_code") or "").strip().upper()
    grounded = bool((draft or {}).get("grounded_in_policy", False))
    cited_policy = (draft or {}).get("cited_policy") if grounded else None
    draft_type = str((draft or {}).get("draft_type") or "neutral_inquiry")

    channel = _resolve_channel_directory(
        mode=mode,
        carrier_name=carrier,
        origin_code=origin_code,
    )
    upstream_leg = _find_upstream_context(target_leg, legs)
    primary_backup = _pick_primary_backup(mode, backup_options)

    # Build concise, accurate Situation / Exact Ask / Policy lines (Zero-PNR, Zero hallucination)
    if mode == "hotel":
        hold_time = (
            _format_local_short(primary_backup["departure_local"])
            if primary_backup and str(primary_backup.get("mode", "")).lower() == "hotel"
            else "late evening"
        )
        incoming_desc = (
            f"{upstream_leg['carrier_name']} {upstream_leg['service_number']}"
            if upstream_leg
            else "my incoming journey"
        )
        situation = (
            f"Due to a delayed or rebooked connection ({incoming_desc}), I will reach "
            f"{carrier} past the standard check-in cutoff for booking {service}."
        )
        exact_ask = (
            f"Please hold my room for late check-in until {hold_time} so my reservation "
            "is not marked as a no-show."
        )
        policy_line = (
            f"Reference: {cited_policy} — requesting written or SMS confirmation of late arrival hold."
            if cited_policy
            else "Polite room-hold request: ask the front desk to note your late ETA and confirm your booking stays active."
        )
        quick_target_label = (
            f"Ask to hold until: {hold_time}" if hold_time != "late evening" else "Ask for: Late Check-In Hold"
        )
        whatsapp_message = (
            f"Hi {carrier} Front Desk, I have a booking ({service}) tonight and will arrive late "
            f"due to a connecting travel delay.\n"
            f"Could you please hold my room until {hold_time} so it is not marked a no-show?\n"
            f"Booking Ref: [INSERT YOUR PNR HERE] | Name: [INSERT PASSENGER NAME]"
        )
    else:
        if upstream_leg and int(upstream_leg.get("delay_minutes") or 0) > 0:
            situation = (
                f"My incoming {upstream_leg['mode']} {upstream_leg['carrier_name']} "
                f"{upstream_leg['service_number']} is delayed by {int(upstream_leg['delay_minutes'])} mins, "
                f"so I cannot make {carrier} {service} ({origin_code} -> {dest_code})."
            )
        else:
            situation = (
                f"An upstream disruption on my itinerary prevents me from boarding "
                f"{carrier} {service} ({origin_code} -> {dest_code})."
            )

        has_named_backup = (
            primary_backup is not None
            and str(primary_backup.get("service_number", "")).upper() != "NEXT-AVAILABLE"
            and str(primary_backup.get("mode", "")).lower() != "hotel"
        )
        if has_named_backup:
            b_carrier = primary_backup["carrier_name"]
            b_svc = primary_backup["service_number"]
            b_dep = _format_local_short(primary_backup["departure_local"])
            b_origin = primary_backup["origin_code"]
            exact_ask = (
                f"Please check if you can move my booking to {b_carrier} {b_svc} "
                f"departing {b_origin} at {b_dep}, or advise the next available option."
            )
            quick_target_label = f"Target backup: {b_svc} • {b_dep}"
            ask_short = f"Can you move me to {b_carrier} {b_svc} at {b_dep} (or the next available departure)?"
        else:
            exact_ask = (
                f"Please advise the next available {mode} departure on {origin_code} -> {dest_code} "
                "and any available rebooking or fee-waiver options."
            )
            quick_target_label = f"Ask for: Next available {origin_code} -> {dest_code}"
            ask_short = f"What is the next available {mode} on {origin_code} -> {dest_code} and what rebooking options apply?"

        policy_line = (
            f"Reference: {cited_policy} — ask if same-day rebooking or fee-waiver rules apply to your fare."
            if cited_policy
            else "Ask politely what same-day rebooking, standby, or credit options are available for your fare (no automatic fee waiver assumed)."
        )
        whatsapp_message = (
            f"Hi {carrier} Support, my incoming connection is delayed and I will miss {service} "
            f"({origin_code} -> {dest_code}).\n"
            f"{ask_short}\n"
            f"PNR: [INSERT YOUR PNR HERE] | Name: [INSERT PASSENGER NAME]"
        )

    wa_num = channel.get("whatsapp_number")
    if wa_num:
        whatsapp_url = f"https://wa.me/{wa_num}?text={quote(whatsapp_message)}"
        whatsapp_label = f"Chat with {channel['whatsapp_bot']} on WhatsApp"
    else:
        whatsapp_url = f"https://wa.me/?text={quote(whatsapp_message)}"
        whatsapp_label = "Open in WhatsApp"

    call_bullets = [
        {"heading": "1. Situation", "text": situation},
        {"heading": "2. Exact Ask", "text": exact_ask},
        {"heading": "3. Policy / Right", "text": policy_line},
    ]
    call_script_copy = "\n".join(
        f"{b['heading']}: {b['text']}" for b in call_bullets
    ) + "\nPNR: [INSERT YOUR PNR HERE] | Name: [INSERT PASSENGER NAME]"

    return {
        "target_leg_service": service,
        "carrier_name": carrier,
        "recipient_name": recipient_name,
        "mode": mode,
        "draft_type": draft_type,
        "grounded_in_policy": grounded,
        "cited_policy": cited_policy,
        "portal": {
            "label": channel["portal_label"],
            "url": channel["portal_url"],
            "note": channel["portal_note"],
            "quick_target_label": quick_target_label,
        },
        "whatsapp": {
            "label": whatsapp_label,
            "bot_name": channel.get("whatsapp_bot"),
            "phone_display": channel.get("whatsapp_display"),
            "url": whatsapp_url,
            "message": whatsapp_message,
        },
        "call_script": {
            "helpline_label": channel.get("helpline_label"),
            "helpline_display": channel.get("helpline_display"),
            "tel_href": channel.get("tel_href"),
            "bullets": call_bullets,
            "copy_text": call_script_copy,
        },
        "email": draft,
    }


def build_fast_help_kit(
    plan: dict[str, Any],
    legs: list[dict[str, Any]] | None = None,
    evaluation: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Build ordered Fast Help Kit items (Self-Service Portal -> WhatsApp -> 30-Sec Counter Script -> Written Proof Email)
    for every impacted carrier or hotel in a recovery plan.
    """
    legs = list(legs or [])
    leg_by_service = {
        str(leg.get("service_number", "")).strip().upper(): leg for leg in legs
    }
    backup_options = list(plan.get("backup_options") or [])
    drafts = list(plan.get("email_drafts") or [])

    items: list[dict[str, Any]] = []
    seen_services: set[str] = set()

    for draft in drafts:
        if not isinstance(draft, dict):
            continue
        svc_key = str(draft.get("target_leg_service") or "").strip().upper()
        if svc_key and svc_key in seen_services:
            continue
        if svc_key:
            seen_services.add(svc_key)
        matched_leg = leg_by_service.get(svc_key)
        items.append(
            _build_item_for_target(
                draft=draft,
                target_leg=matched_leg,
                legs=legs,
                backup_options=backup_options,
            )
        )

    # Fallback: if a plan had zero email drafts, still build a Fast Help Kit for the broken stop
    if not items and legs:
        broken_leg = None
        for conn in (evaluation or {}).get("connections") or []:
            if conn.get("status") == "RED":
                broken_leg = next(
                    (l for l in legs if l.get("leg_order") == conn.get("to_leg_order")),
                    None,
                )
                if broken_leg:
                    break
        target_leg = broken_leg or legs[-1]
        items.append(
            _build_item_for_target(
                draft=None,
                target_leg=target_leg,
                legs=legs,
                backup_options=backup_options,
            )
        )

    return items


def enrich_plan_with_fast_help_kit(
    plan: dict[str, Any] | None,
    legs: list[dict[str, Any]] | None = None,
    evaluation: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Attach freshly built Fast Help Kit channels onto a recovery plan dict."""
    if not plan or not isinstance(plan, dict):
        return plan
    enriched = dict(plan)
    enriched["fast_help_kit"] = build_fast_help_kit(
        plan=enriched,
        legs=legs,
        evaluation=evaluation,
    )
    return enriched