from datetime import datetime
import re
from typing import Any
from zoneinfo import ZoneInfo
from app.services.buffer_engine import parse_utc_iso

IST = ZoneInfo("Asia/Kolkata")
AIRSEWA_URL = "https://www.civilaviation.gov.in/airsewa"
RAILMADAD_URL = "https://railmadad.indianrailways.gov.in/"
WEATHER_KEYWORDS = ("fog", "weather", "rain", "storm", "snow", "wind", "visibility", "cyclone")
_WEATHER_RE = re.compile(r"\b(?:" + "|".join(WEATHER_KEYWORDS) + r")\b", re.IGNORECASE)


def _format_local_hhmm(local_ts: str) -> str:
    cleaned = str(local_ts or "").strip()
    if len(cleaned) >= 16:
        return f"{cleaned[11:16]} IST"
    return cleaned


def _safe_parse_utc(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return parse_utc_iso(str(ts))
    except Exception:
        return None


def _flight_block_minutes(leg: dict[str, Any]) -> int:
    dep = _safe_parse_utc(leg.get("scheduled_dep_utc"))
    arr = _safe_parse_utc(leg.get("scheduled_arr_utc"))
    if dep and arr and arr > dep:
        return max(30, int((arr - dep).total_seconds() // 60))
    return 150


def _is_overnight_departure_ist(leg: dict[str, Any]) -> bool:
    dep = _safe_parse_utc(leg.get("scheduled_dep_utc"))
    if not dep:
        return False
    hour = dep.astimezone(IST).hour
    return hour >= 20 or hour < 3


def _dgca_meal_threshold_mins(block_mins: int) -> int:
    """DGCA CAR Sec 3, Series M, Part IV: 2h (<=2.5h), 3h (>2.5-5h), 4h (>5h)."""
    if block_mins <= 150:
        return 120
    if block_mins <= 300:
        return 180
    return 240


def _locate_disruption_context(
    plan: dict[str, Any],
    legs: list[dict[str, Any]],
    evaluation: dict[str, Any] | None,
) -> dict[str, Any]:
    sorted_legs = sorted(legs, key=lambda l: int(l.get("leg_order") or 0))
    eval_dict = evaluation or {}

    trigger_leg: dict[str, Any] | None = None
    affected_leg: dict[str, Any] | None = None

    for conn in eval_dict.get("connections") or []:
        if conn.get("status") == "RED":
            from_order = conn.get("from_leg_order")
            to_order = conn.get("to_leg_order")
            trigger_leg = next(
                (l for l in sorted_legs if l.get("leg_order") == from_order), None
            )
            affected_leg = next(
                (l for l in sorted_legs if l.get("leg_order") == to_order), None
            )
            if trigger_leg and affected_leg:
                break

    if not trigger_leg and sorted_legs:
        trig_id = plan.get("triggered_by_leg_id") or eval_dict.get("triggered_by_leg_id")
        trigger_leg = next((l for l in sorted_legs if l.get("id") == trig_id), sorted_legs[0])

    if not affected_leg and trigger_leg and len(sorted_legs) > 1:
        trig_idx = next(
            (idx for idx, l in enumerate(sorted_legs) if l.get("id") == trigger_leg.get("id")),
            0,
        )
        if trig_idx + 1 < len(sorted_legs):
            affected_leg = sorted_legs[trig_idx + 1]

    downstream_hotel = next(
        (
            l
            for l in sorted_legs
            if str(l.get("mode", "")).strip().lower() == "hotel"
            and l is not affected_leg
        ),
        None,
    )

    explicit_reason = str((trigger_leg or {}).get("reported_delay_reason") or "").strip().lower()
    if explicit_reason:
        is_weather_related = bool(_WEATHER_RE.search(explicit_reason))
    else:
        summary_blob = " ".join(
            str(x or "")
            for x in (
                plan.get("impact_summary"),
                eval_dict.get("impact_summary"),
            )
        )
        is_weather_related = bool(_WEATHER_RE.search(summary_blob))

    return {
        "legs": sorted_legs,
        "trigger_leg": trigger_leg,
        "affected_leg": affected_leg,
        "downstream_hotel": downstream_hotel,
        "is_weather_related": is_weather_related,
    }


def _classify_scenario(ctx: dict[str, Any], backups: list[dict[str, Any]]) -> str:
    trigger = ctx.get("trigger_leg") or {}
    affected = ctx.get("affected_leg") or {}
    trig_mode = str(trigger.get("mode", "")).strip().lower()
    aff_mode = str(affected.get("mode", "")).strip().lower()
    trig_delay = max(0, int(trigger.get("delay_minutes") or 0))

    # Hotel-only cutoff risk (e.g., on-time rebooked flight landing past hotel cutoff)
    if aff_mode == "hotel" and (
        trig_delay == 0
        or (backups and all(str(b.get("mode", "")).lower() == "hotel" for b in backups))
    ):
        if trig_mode == "flight" and trig_delay >= 60:
            return "direct_flight_delay"
        return "hotel_late_checkin"

    # Delayed flight directly breaking downstream hotel/connection
    if trig_mode == "flight" and trig_delay > 0:
        return "direct_flight_delay"

    # Separate-ticket self-transfer (delayed train/bus breaking an onward flight)
    if aff_mode == "flight" and trig_mode in {"train", "bus"}:
        return "self_transfer_to_flight"

    if trig_mode == "train" or aff_mode == "train":
        return "rail_disruption"

    if trig_mode == "bus" or aff_mode == "bus":
        return "bus_disruption"

    return "general_disruption"


def build_action_checklist(
    plan: dict[str, Any],
    legs: list[dict[str, Any]] | None = None,
    evaluation: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Generate a deterministic, ordered 3-5 step action checklist so a stressed traveler
    knows the exact sequence to act in without decision fatigue.
    """
    ctx = _locate_disruption_context(plan, list(legs or []), evaluation)
    backups = [b for b in (plan.get("backup_options") or []) if isinstance(b, dict)]
    scenario = _classify_scenario(ctx, backups)

    trigger = ctx.get("trigger_leg") or {}
    affected = ctx.get("affected_leg") or {}
    downstream_hotel = ctx.get("downstream_hotel")

    trig_carrier = str(trigger.get("carrier_name") or "your carrier").strip()
    trig_svc = str(trigger.get("service_number") or "your ride").strip()
    trig_delay = max(0, int(trigger.get("delay_minutes") or 0))
    aff_carrier = str(affected.get("carrier_name") or trig_carrier).strip()
    aff_svc = str(affected.get("service_number") or trig_svc).strip()

    top_backup = backups[0] if backups else None
    has_verified_backup = (
        top_backup is not None
        and top_backup.get("is_catalog_verified", True)
        and str(top_backup.get("service_number", "")).upper() != "NEXT-AVAILABLE"
    )

    steps: list[dict[str, Any]] = []

    if scenario == "hotel_late_checkin":
        hotel_name = aff_carrier or "your hotel"
        hold_time = (
            _format_local_hhmm(top_backup["departure_local"])
            if top_backup
            else "your updated ETA"
        )
        steps = [
            {
                "id": "hotel-notify",
                "title": f"Message or call {hotel_name} front desk now",
                "detail": f"Use the Fast Help Kit WhatsApp message or Google Maps listing to request a room hold until {hold_time}.",
                "priority": "now",
            },
            {
                "id": "hotel-confirm-proof",
                "title": "Ask for written confirmation & staff name",
                "detail": "Save a WhatsApp reply, email, or the front-desk agent's name so your room is not marked a no-show.",
                "priority": "now",
            },
            {
                "id": "hotel-update-trip",
                "title": "Click \"Hotel Confirmed Late Check-In — Update My Trip\"",
                "detail": f"Updates your check-in cutoff to {hold_time} and recalculates your full timeline back to On Time.",
                "priority": "next",
            },
        ]
        return steps

    if scenario == "direct_flight_delay":
        block_mins = _flight_block_minutes(trigger)
        meal_mins = _dgca_meal_threshold_mins(block_mins)
        steps.append(
            {
                "id": "flight-checkin",
                "title": f"Check in on time for {trig_carrier} {trig_svc}",
                "detail": "DGCA delay care requires passengers to have checked in on time even when a delay is already posted.",
                "priority": "now",
            }
        )
        if trig_delay >= meal_mins:
            steps.append(
                {
                    "id": "flight-meals",
                    "title": f"Ask the {trig_carrier} gate desk for a meal voucher",
                    "detail": f"Your +{trig_delay}m delay exceeds the {meal_mins // 60}-hour DGCA meal threshold for this flight duration (ask even during weather delays).",
                    "priority": "now",
                }
            )
        if trig_delay >= 360:
            steps.append(
                {
                    "id": "flight-rebook-refund",
                    "title": "Choose a free alternate flight or full refund",
                    "detail": "Delays past 6 hours on domestic flights let you pick an alternate flight or a full refund (never forced into a credit shell).",
                    "priority": "now",
                }
            )
        elif has_verified_backup and top_backup and str(top_backup.get("mode", "")).lower() != "hotel":
            dep_hhmm = _format_local_hhmm(top_backup["departure_local"])
            steps.append(
                {
                    "id": "flight-backup",
                    "title": f"Check seats on {top_backup['carrier_name']} {top_backup['service_number']} ({dep_hhmm})",
                    "detail": "Compare staying on your delayed flight vs. switching via the carrier portal in the Fast Help Kit.",
                    "priority": "next",
                }
            )
        steps.append(
            {
                "id": "flight-proof",
                "title": "Save delay proof right away",
                "detail": "Snap a photo of the airport departure board, screenshot the airline SMS/app status, and keep any food receipts.",
                "priority": "next",
            }
        )
        hotel_target = affected if str(affected.get("mode", "")).lower() == "hotel" else downstream_hotel
        if hotel_target:
            steps.append(
                {
                    "id": "flight-hotel-notice",
                    "title": f"Send a late check-in note to {hotel_target.get('carrier_name', 'your hotel')}",
                    "detail": "Warn the front desk before their check-in cutoff using the Fast Help Kit WhatsApp tab.",
                    "priority": "next",
                }
            )
        return steps

    # Transit self-transfer, rail, bus, or general disruption
    if has_verified_backup and top_backup:
        dep_hhmm = _format_local_hhmm(top_backup["departure_local"])
        steps.append(
            {
                "id": "check-backup-seat",
                "title": f"Check live seats on {top_backup['carrier_name']} {top_backup['service_number']} ({dep_hhmm})",
                "detail": "Open the official booking link above to verify real-time availability before seats sell out.",
                "priority": "now",
            }
        )
    else:
        steps.append(
            {
                "id": "check-next-departure",
                "title": f"Check the next catchable departure for {aff_carrier} {aff_svc}",
                "detail": "Use the official link above to find the earliest departure after your updated arrival.",
                "priority": "now",
            }
        )

    steps.append(
        {
            "id": "contact-carrier",
            "title": f"Contact {aff_carrier} via Fast Help Kit before {aff_svc} closes",
            "detail": "Try the Self-Service Portal or WhatsApp first—request same-day rebooking or airport-tax refund if cancelling.",
            "priority": "now",
        }
    )

    if scenario == "self_transfer_to_flight" or scenario == "rail_disruption":
        tdr_note = (
            "Your train delay is 3+ hours—if you have not boarded, file an IRCTC TDR before actual departure for a 100% refund."
            if trig_delay >= 180
            else "Screenshot your live delay status now; if a train reaches 3+ hours late before boarding, IRCTC TDR unlocks a 100% refund."
        )
        steps.append(
            {
                "id": "save-delay-proof",
                "title": f"Save proof of {trig_carrier} {trig_svc} delay (+{trig_delay}m)",
                "detail": tdr_note,
                "priority": "next",
            }
        )

    if downstream_hotel:
        steps.append(
            {
                "id": "notify-hotel",
                "title": f"Notify {downstream_hotel.get('carrier_name', 'your hotel')} of your later arrival",
                "detail": "Switch to the hotel tab in the Fast Help Kit and send the room-hold message so your room stays reserved.",
                "priority": "next",
            }
        )

    if has_verified_backup:
        steps.append(
            {
                "id": "apply-backup-update",
                "title": "Click \"I Booked This — Update My Trip\" once rebooked",
                "detail": "Swaps the missed stop on your timeline and recalculates downstream connections automatically.",
                "priority": "later",
            }
        )

    return steps


def build_passenger_rights(
    plan: dict[str, Any],
    legs: list[dict[str, Any]] | None = None,
    evaluation: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Deterministic India passenger-rights evaluator (DGCA CAR Section 3, Series M, Part IV
    + IRCTC 3-Hour TDR rule + Self-Transfer & Hotel Hold honesty guardrails).
    """
    ctx = _locate_disruption_context(plan, list(legs or []), evaluation)
    backups = [b for b in (plan.get("backup_options") or []) if isinstance(b, dict)]
    scenario = _classify_scenario(ctx, backups)

    trigger = ctx.get("trigger_leg") or {}
    affected = ctx.get("affected_leg") or {}
    trig_mode = str(trigger.get("mode", "")).strip().lower()
    trig_delay = max(0, int(trigger.get("delay_minutes") or 0))
    is_weather = bool(ctx.get("is_weather_related"))

    if scenario == "direct_flight_delay":
        block_mins = _flight_block_minutes(trigger)
        meal_mins = _dgca_meal_threshold_mins(block_mins)
        overnight = _is_overnight_departure_ist(trigger)

        badges: list[dict[str, str]] = []
        rules: list[str] = []

        if trig_delay >= meal_mins:
            if is_weather:
                badges.append({"label": "Weather Delay — Ask Gate for Care", "tone": "amber"})
                rules.append(
                    f"Delay (+{trig_delay}m) crosses the {meal_mins // 60}h DGCA meal threshold, but weather/fog is classed as extraordinary circumstances where mandatory meals/hotels can be waived—still ask airline staff politely."
                )
            else:
                badges.append({"label": "Free Meals Eligible (DGCA)", "tone": "green"})
                rules.append(
                    f"Free meals & refreshments are required under DGCA rules once delay reaches {meal_mins // 60}+ hours (for passengers checked in on time)."
                )
        else:
            badges.append({"label": f"Meals Unlock at {meal_mins // 60}h Delay", "tone": "blue"})
            rules.append(
                f"For this flight duration, DGCA free meals & refreshments trigger once delay reaches {meal_mins // 60} hours (currently +{trig_delay}m)."
            )

        if trig_delay >= 360:
            badges.append({"label": "Full Refund or Alternate Flight", "tone": "green"})
            rules.append(
                "Domestic delay past 6 hours entitles you to choose either a free alternate flight or a full refund—airlines cannot force a credit shell."
            )
        else:
            rules.append(
                "If a domestic flight delay crosses 6 hours, you may opt for a free alternate flight or a full refund (never forced into a credit shell)."
            )

        if (overnight and trig_delay > 360) or trig_delay > 1440:
            badges.append({"label": "Free Hotel + Transfers Eligible", "tone": "green"})
            rules.append(
                "Overnight delays (>6h for 8 PM–3 AM departures) or delays >24h qualify for airline-arranged hotel accommodation and airport transfers (subject to weather exceptions)."
            )

        return {
            "jurisdiction": "India DGCA CAR (Sec 3, Series M, Part IV)",
            "headline": "Your Flight Delay Rights",
            "summary": "Deterministic summary of India DGCA passenger protections based on your flight's duration and delay.",
            "badges": badges,
            "rules": rules,
            "proof_to_save": [
                "Photo of the airport departure board showing the delayed time.",
                "Screenshot of the airline's delay SMS, WhatsApp, or app status.",
                "Printed boarding pass, meal receipts, and a written delay certificate from the counter.",
            ],
            "escalation_links": [
                {"label": "File a Grievance on AirSewa", "url": AIRSEWA_URL},
            ],
            "disclaimer": "Informational summary of India DGCA guidelines—not formal legal advice.",
        }

    if scenario == "self_transfer_to_flight":
        badges = [
            {"label": "Separate-Ticket Self-Transfer", "tone": "amber"},
            {"label": "Unused Airport Taxes Refundable", "tone": "green"},
        ]
        rules = [
            "DGCA flight-delay compensation & meals apply only when the airline delays or cancels your flight—not when a separately booked train or bus causes a missed self-transfer.",
            "Even on non-refundable missed domestic flight tickets, DGCA rules require airlines to refund statutory airport taxes & fees (UDF/PSF) if you do not fly.",
            "Show proof of your upstream delay at the airline counter or Plan B desk to request a goodwill same-day switch before your original flight closes.",
        ]
        if trig_mode == "train":
            if trig_delay >= 180:
                badges.append({"label": "IRCTC 3h+ TDR Full Refund Eligible", "tone": "green"})
                rules.append(
                    f"Train delay (+{trig_delay}m) exceeds 3 hours: if you have not boarded, filing an IRCTC TDR before actual train departure qualifies for a 100% fare refund."
                )
            else:
                rules.append(
                    f"Indian Railways TDR rule: if a train runs 3+ hours late at your boarding station (currently +{trig_delay}m) and you choose not to board, file a TDR before actual departure for a full refund."
                )

        links = [{"label": "AirSewa (Airline Tax / Refund Help)", "url": AIRSEWA_URL}]
        if trig_mode == "train":
            links.append({"label": "RailMadad (Railway Help)", "url": RAILMADAD_URL})

        return {
            "jurisdiction": "India DGCA & IRCTC Self-Transfer Guide",
            "headline": "Know Your Rights on Separate Tickets",
            "summary": "Honest breakdown of what carriers owe—and how to protect your refund—when a separate train or bus breaks a flight.",
            "badges": badges,
            "rules": rules,
            "proof_to_save": [
                "Screenshot of live train/bus delay status (NTES, operator SMS, or WhatsApp alert).",
                "Original flight invoice & booking receipt for claiming unused airport taxes (UDF/PSF).",
                "Chat transcript or counter reference number if you request a goodwill rebooking waiver.",
            ],
            "escalation_links": links,
            "disclaimer": "Informational summary of India DGCA & IRCTC rules—verify fare terms directly with your carrier.",
        }

    if scenario == "hotel_late_checkin":
        hotel_name = str(affected.get("carrier_name") or "your hotel").strip()
        return {
            "jurisdiction": "Hotel Late Arrival & Room-Hold Protection",
            "headline": "Protect Your Prepaid Room",
            "summary": f"Key steps to prevent {hotel_name} from marking your booking as a no-show after cutoff.",
            "badges": [
                {"label": "No-Show Risk After Cutoff", "tone": "amber"},
                {"label": "Written Confirmation Protects You", "tone": "green"},
            ],
            "rules": [
                "Many prepaid hotels automatically release rooms and charge a no-show penalty if you arrive past cutoff without prior notice.",
                "Sending a timestamped WhatsApp or email before the cutoff—and getting a reply with your updated ETA—protects your room.",
                "If your late arrival came from a delayed flight or train, keep that carrier proof for travel insurance or employer expense claims.",
            ],
            "proof_to_save": [
                "Screenshot of the hotel's WhatsApp/email confirmation holding your room.",
                "Name of the front-desk staff member and time you called.",
                "Updated boarding pass or delay alert showing why you arrived late.",
            ],
            "escalation_links": [],
            "disclaimer": "Hotel cancellation and late check-in terms vary by property and booking rate.",
        }

    # Rail, Bus, or General Disruption
    badges = []
    rules = []
    links = []
    if scenario == "rail_disruption":
        if trig_delay >= 180:
            badges.append({"label": "IRCTC 3h+ TDR Full Refund Eligible", "tone": "green"})
        else:
            badges.append({"label": "IRCTC Full Refund Unlocks at 3h Delay", "tone": "blue"})
        rules.extend(
            [
                "Under IRCTC rules, if your train runs more than 3 hours late at your boarding station and you choose not to travel, filing a TDR online before actual departure gives a full fare refund.",
                "If a train is fully cancelled by Indian Railways, confirmed e-tickets receive an automatic full refund without needing a TDR.",
                "Note: Separate connecting bookings on IRCTC are not automatically refunded for missed onward trains.",
            ]
        )
        links.append({"label": "Open RailMadad Portal", "url": RAILMADAD_URL})
    else:
        badges.append({"label": "Keep Delay Proof for Rescheduling", "tone": "blue"})
        rules.extend(
            [
                "Ask the operator for an earlier or alternate coach seat on the same corridor before cancelling manually.",
                "Save operator SMS or live GPS delay screenshots in case you need to request a cancellation fee waiver or claim travel insurance.",
            ]
        )

    return {
        "jurisdiction": "India Passenger Rights & Delay Guide",
        "headline": "Know Your Rights & Proof to Save",
        "summary": "Practical refund and escalation rules that apply to this disruption.",
        "badges": badges,
        "rules": rules,
        "proof_to_save": [
            "Screenshot of the official live delay status or operator SMS with timestamp.",
            "Booking receipt and payment confirmation.",
            "Any support chat reference number or complaint ID.",
        ],
        "escalation_links": links,
        "disclaimer": "Informational summary of standard India travel rules—verify exact terms with your operator.",
    }


def enrich_plan_with_guidance(
    plan: dict[str, Any] | None,
    legs: list[dict[str, Any]] | None = None,
    evaluation: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Attach deterministic action_checklist and passenger_rights to a recovery plan dict."""
    if not plan or not isinstance(plan, dict):
        return plan
    enriched = dict(plan)
    enriched["action_checklist"] = build_action_checklist(
        plan=enriched,
        legs=legs,
        evaluation=evaluation,
    )
    enriched["passenger_rights"] = build_passenger_rights(
        plan=enriched,
        legs=legs,
        evaluation=evaluation,
    )
    return enriched