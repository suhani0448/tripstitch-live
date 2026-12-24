from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo
from app.models.recovery import BackupOption, BookingHandOff
from app.services.booking_handoff import build_booking_handoff
from app.services.buffer_engine import evaluate_trip_buffers, parse_utc_iso
from app.services.transfer_matrix import estimate_transfer

IST = ZoneInfo("Asia/Kolkata")

# Verified synthetic backup schedules for core demo corridors.
# Tuple fields: (carrier_name, service_number, origin_code, dep_hhmm_ist, duration_mins, est_cost_inr)
CORRIDOR_BACKUP_SCHEDULES: dict[tuple[str, str, str], list[tuple[str, str, str, str, int, int]]] = {
    ("flight", "DEL", "COK"): [
        ("IndiGo", "6E-218", "DEL-T1", "14:30", 195, 5800),
        ("IndiGo", "6E-512", "DEL-T1", "16:45", 195, 6200),
        ("Air India", "AI-467", "DEL-T3", "18:30", 195, 7400),
        ("Akasa Air", "QP-1519", "DEL-T2", "20:15", 190, 5950),
    ],
    ("flight", "DEL", "BLR"): [
        ("Air India", "AI-807", "DEL-T3", "05:45", 170, 6800),
        ("IndiGo", "6E-2019", "DEL-T1", "07:20", 165, 5900),
        ("IndiGo", "6E-2131", "DEL-T1", "10:15", 165, 5500),
    ],
    ("flight", "DEL", "BOM"): [
        ("IndiGo", "6E-5312", "DEL-T1", "15:15", 130, 5200),
        ("Air India", "AI-865", "DEL-T3", "17:00", 135, 6400),
        ("IndiGo", "6E-6204", "DEL-T1", "19:30", 130, 5400),
    ],
    ("train", "JP", "NDLS"): [
        ("Indian Railways", "12957", "JP", "16:10", 290, 1150),
        ("Indian Railways", "12016", "JP", "17:50", 280, 1250),
    ],
}


def _hub_base(code: str) -> str:
    return code.strip().upper().split("-", 1)[0]


def _local_hhmm_to_utc(base_date_local: datetime, hhmm: str, day_offset: int = 0) -> datetime:
    hour, minute = map(int, hhmm.split(":"))
    target_date = base_date_local.date() + timedelta(days=day_offset)
    local_dt = datetime(target_date.year, target_date.month, target_date.day, hour, minute, tzinfo=IST)
    return local_dt.astimezone(timezone.utc)


def _ceil_to_quarter_hour(dt: datetime) -> datetime:
    dt = dt.replace(second=0, microsecond=0)
    remainder = dt.minute % 15
    if remainder == 0:
        return dt
    return dt + timedelta(minutes=(15 - remainder))


def build_hotel_late_checkin_option(
    incoming_leg: dict[str, Any],
    hotel_leg: dict[str, Any],
) -> BackupOption:
    """
    Build an actionable late check-in room-hold recovery option when a flight/train/bus
    arrives past a hotel's check-in cutoff (instead of searching for nonexistent hotel departures).
    """
    incoming_arr_utc = parse_utc_iso(
        incoming_leg.get("estimated_arr_utc") or incoming_leg["scheduled_arr_utc"]
    )
    old_cutoff_utc = parse_utc_iso(hotel_leg["scheduled_dep_utc"])
    checkout_utc = parse_utc_iso(hotel_leg["scheduled_arr_utc"])

    est = estimate_transfer(
        arrival_code=incoming_leg["destination_code"],
        next_origin_code=hotel_leg["origin_code"],
        prev_mode=incoming_leg["mode"],
        next_mode="hotel",
        explicit_cutoff_mins=hotel_leg.get("checkin_cutoff_mins"),
    )
    est_hotel_arr_utc = incoming_arr_utc + timedelta(minutes=est.total_required_mins)
    shortfall_mins = max(1, int((est_hotel_arr_utc - old_cutoff_utc).total_seconds() // 60))

    # Recommend extending the check-in cutoff to +45 mins past estimated hotel arrival (rounded up to 15m)
    extended_cutoff_utc = _ceil_to_quarter_hour(est_hotel_arr_utc + timedelta(minutes=45))
    max_safe_cutoff_utc = checkout_utc - timedelta(minutes=30)
    if max_safe_cutoff_utc > est_hotel_arr_utc and extended_cutoff_utc > max_safe_cutoff_utc:
        extended_cutoff_utc = max_safe_cutoff_utc

    spare_after_hold = max(
        0, int((extended_cutoff_utc - est_hotel_arr_utc).total_seconds() // 60)
    )

    new_cutoff_local = extended_cutoff_utc.astimezone(IST).strftime("%Y-%m-%dT%H:%M")
    checkout_local = checkout_utc.astimezone(IST).strftime("%Y-%m-%dT%H:%M")
    est_arr_hhmm = est_hotel_arr_utc.astimezone(IST).strftime("%H:%M IST")
    old_cutoff_hhmm = old_cutoff_utc.astimezone(IST).strftime("%H:%M IST")
    new_cutoff_hhmm = extended_cutoff_utc.astimezone(IST).strftime("%H:%M IST")

    handoff = BookingHandOff.model_validate(
        build_booking_handoff(
            mode="hotel",
            carrier_name=hotel_leg["carrier_name"],
            service_number=hotel_leg["service_number"],
            origin_code=hotel_leg["origin_code"],
            destination_code=hotel_leg["destination_code"],
            departure_local=new_cutoff_local,
        )
    )

    return BackupOption(
        option_id="hotel-hold-1",
        mode="hotel",
        carrier_name=hotel_leg["carrier_name"],
        service_number=hotel_leg["service_number"],
        origin_code=hotel_leg["origin_code"],
        destination_code=hotel_leg["destination_code"],
        departure_local=new_cutoff_local,
        arrival_local=checkout_local,
        catch_buffer_mins=spare_after_hold,
        estimated_extra_cost_inr=None,
        downstream_note=(
            f"Estimated arrival at {hotel_leg['carrier_name']} is {est_arr_hhmm} "
            f"({shortfall_mins}m past your {old_cutoff_hhmm} cutoff after {est.transfer_mins}m transfer). "
            f"Ask the front desk to hold your room until {new_cutoff_hhmm}, then update your trip."
        ),
        is_catalog_verified=True,
        booking_handoff=handoff,
    )


def find_catchable_backups(
    delayed_prev_leg: dict[str, Any],
    missed_leg: dict[str, Any],
    downstream_legs: list[dict[str, Any]] | None = None,
    max_options: int = 3,
) -> list[BackupOption]:
    """
    Find backup departures that are mathematically catchable AFTER the delayed
    upstream leg arrives, accounting for real hub transfer time and check-in cutoff.
    For late hotel check-in cutoffs, returns a dedicated room-hold recovery option.
    """
    mode = str(missed_leg["mode"]).strip().lower()
    if mode == "hotel":
        return [build_hotel_late_checkin_option(delayed_prev_leg, missed_leg)]

    downstream_legs = downstream_legs or []
    prev_arr_utc = parse_utc_iso(
        delayed_prev_leg.get("estimated_arr_utc") or delayed_prev_leg["scheduled_arr_utc"]
    )
    missed_dep_utc = parse_utc_iso(missed_leg["scheduled_dep_utc"])

    origin_base = _hub_base(missed_leg["origin_code"])
    dest_base = _hub_base(missed_leg["destination_code"])

    downstream_hotel = next(
        (leg for leg in downstream_legs if str(leg.get("mode", "")).lower() == "hotel"),
        None,
    )
    hotel_cutoff_utc = (
        parse_utc_iso(downstream_hotel["scheduled_dep_utc"]) if downstream_hotel else None
    )

    candidates = CORRIDOR_BACKUP_SCHEDULES.get((mode, origin_base, dest_base), [])
    base_local = missed_dep_utc.astimezone(IST)
    catchable: list[BackupOption] = []

    for day_offset in (0, 1):
        for carrier, svc_num, dep_terminal, dep_hhmm, duration_mins, est_cost in candidates:
            cand_dep_utc = _local_hhmm_to_utc(base_local, dep_hhmm, day_offset=day_offset)

            if cand_dep_utc <= missed_dep_utc:
                continue

            est = estimate_transfer(
                arrival_code=delayed_prev_leg["destination_code"],
                next_origin_code=dep_terminal,
                prev_mode=delayed_prev_leg["mode"],
                next_mode=mode,
            )
            earliest_catchable_utc = prev_arr_utc + timedelta(minutes=est.total_required_mins)
            spare_mins = int((cand_dep_utc - earliest_catchable_utc).total_seconds() // 60)

            if spare_mins < 0:
                continue

            cand_arr_utc = cand_dep_utc + timedelta(minutes=duration_mins)
            dep_local_str = cand_dep_utc.astimezone(IST).strftime("%Y-%m-%dT%H:%M")
            arr_local_str = cand_arr_utc.astimezone(IST).strftime("%Y-%m-%dT%H:%M")

            if downstream_hotel and hotel_cutoff_utc is not None:
                hotel_est = estimate_transfer(
                    arrival_code=missed_leg["destination_code"],
                    next_origin_code=downstream_hotel["origin_code"],
                    prev_mode=mode,
                    next_mode="hotel",
                )
                est_hotel_arrival = cand_arr_utc + timedelta(minutes=hotel_est.total_required_mins)
                if est_hotel_arrival > hotel_cutoff_utc:
                    hotel_arr_local = est_hotel_arrival.astimezone(IST).strftime("%H:%M IST")
                    cutoff_local = hotel_cutoff_utc.astimezone(IST).strftime("%H:%M IST")
                    downstream_note = (
                        f"Catchable (+{spare_mins}m buffer), but reaches {downstream_hotel['carrier_name']} "
                        f"around {hotel_arr_local} (after {cutoff_local} cutoff) — send late check-in notice."
                    )
                else:
                    downstream_note = (
                        f"Catchable (+{spare_mins}m buffer) and arrives before "
                        f"{downstream_hotel['carrier_name']} check-in cutoff."
                    )
            else:
                downstream_note = (
                    f"Catchable with +{spare_mins} mins spare buffer after "
                    f"{est.transfer_mins}m transfer + {est.cutoff_mins}m check-in cutoff."
                )

            handoff = BookingHandOff.model_validate(
                build_booking_handoff(
                    mode=mode,
                    carrier_name=carrier,
                    service_number=svc_num,
                    origin_code=dep_terminal,
                    destination_code=missed_leg["destination_code"],
                    departure_local=dep_local_str,
                )
            )

            catchable.append(
                BackupOption(
                    option_id=f"opt-{len(catchable) + 1}",
                    mode=mode,
                    carrier_name=carrier,
                    service_number=svc_num,
                    origin_code=dep_terminal,
                    destination_code=missed_leg["destination_code"],
                    departure_local=dep_local_str,
                    arrival_local=arr_local_str,
                    catch_buffer_mins=spare_mins,
                    estimated_extra_cost_inr=est_cost,
                    downstream_note=downstream_note,
                    is_catalog_verified=True,
                    booking_handoff=handoff,
                )
            )
            if len(catchable) >= max_options:
                return catchable

    if catchable:
        return catchable

    est = estimate_transfer(
        arrival_code=delayed_prev_leg["destination_code"],
        next_origin_code=missed_leg["origin_code"],
        prev_mode=delayed_prev_leg["mode"],
        next_mode=mode,
    )
    earliest_utc = prev_arr_utc + timedelta(minutes=est.total_required_mins)
    earliest_local = earliest_utc.astimezone(IST).strftime("%Y-%m-%dT%H:%M")

    fallback_handoff = BookingHandOff.model_validate(
        build_booking_handoff(
            mode=mode,
            carrier_name=missed_leg["carrier_name"],
            service_number="NEXT-AVAILABLE",
            origin_code=missed_leg["origin_code"],
            destination_code=missed_leg["destination_code"],
            departure_local=earliest_local,
        )
    )

    return [
        BackupOption(
            option_id="opt-manual-1",
            mode=mode,
            carrier_name=missed_leg["carrier_name"],
            service_number="NEXT-AVAILABLE",
            origin_code=missed_leg["origin_code"],
            destination_code=missed_leg["destination_code"],
            departure_local=earliest_local,
            arrival_local=(earliest_utc + timedelta(hours=3)).astimezone(IST).strftime("%Y-%m-%dT%H:%M"),
            catch_buffer_mins=0,
            estimated_extra_cost_inr=None,
            downstream_note=(
                f"No static backup timetable stored for {origin_base} -> {dest_base}. "
                f"Request the next {missed_leg['carrier_name']} departure at or after {earliest_local} IST."
            ),
            is_catalog_verified=False,
            booking_handoff=fallback_handoff,
        )
    ]


def heal_stale_hotel_options(
    plan: dict[str, Any] | None,
    legs: list[dict[str, Any]],
    evaluation: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """
    Auto-upgrade any older saved recovery plan that stored an unverified hotel fallback
    ('NEXT-AVAILABLE') into a verified hotel-hold-1 option so the traveler can extend
    their check-in cutoff in one click without regenerating the plan.
    """
    if not plan or not isinstance(plan, dict):
        return plan

    options = plan.get("backup_options")
    if not isinstance(options, list) or not options:
        return plan

    has_stale_hotel = any(
        isinstance(opt, dict)
        and str(opt.get("mode", "")).strip().lower() == "hotel"
        and (
            not opt.get("is_catalog_verified", True)
            or str(opt.get("service_number", "")).strip().upper() == "NEXT-AVAILABLE"
        )
        for opt in options
    )
    if not has_stale_hotel:
        return plan

    eval_dict = evaluation or evaluate_trip_buffers(legs).to_dict()
    for conn in eval_dict.get("connections") or []:
        if conn.get("status") != "RED":
            continue
        from_leg = next((l for l in legs if l.get("leg_order") == conn.get("from_leg_order")), None)
        to_leg = next((l for l in legs if l.get("leg_order") == conn.get("to_leg_order")), None)
        if from_leg and to_leg and str(to_leg.get("mode", "")).strip().lower() == "hotel":
            healed = build_hotel_late_checkin_option(from_leg, to_leg).model_dump()
            updated_plan = dict(plan)
            updated_plan["backup_options"] = [healed]
            return updated_plan

    return plan
