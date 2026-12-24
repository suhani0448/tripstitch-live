from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import re
from typing import Any, Literal
from app.services.transfer_matrix import estimate_transfer

StatusLevel = Literal["GREEN", "YELLOW", "RED"]

SAFE_BUFFER_THRESHOLD_MINS = 30
STANDALONE_DELAY_WARNING_MINS = 30
STATUS_SEVERITY: dict[StatusLevel, int] = {"GREEN": 0, "YELLOW": 1, "RED": 2}
_FRAC_SEC_RE = re.compile(r"\.(\d+)")


def parse_utc_iso(ts: str) -> datetime:
    """
    Parse ISO-8601 UTC timestamps safely on Python 3.10+.
    Handles trailing 'Z' and PostgreSQL TIMESTAMPTZ fractional seconds of any length.
    """
    cleaned = ts.strip()
    if cleaned.endswith(("Z", "z")):
        cleaned = cleaned[:-1] + "+00:00"
    cleaned = _FRAC_SEC_RE.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), cleaned)
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _worst_status(a: StatusLevel, b: StatusLevel) -> StatusLevel:
    return a if STATUS_SEVERITY[a] >= STATUS_SEVERITY[b] else b


@dataclass(frozen=True)
class ConnectionBreakdown:
    from_leg_order: int
    to_leg_order: int
    from_service: str
    to_service: str
    from_code: str
    to_code: str
    raw_gap_mins: int
    transfer_mins: int
    cutoff_mins: int
    total_required_mins: int
    net_buffer_mins: int
    status: StatusLevel
    notes: str


@dataclass(frozen=True)
class LegEvaluation:
    leg_id: str | None
    leg_order: int
    service_number: str
    mode: str
    delay_minutes: int
    estimated_arr_utc: str
    buffer_to_next_mins: int | None
    leg_status: StatusLevel
    cascade_impacted: bool
    status_reason: str


@dataclass(frozen=True)
class TripEvaluation:
    overall_status: StatusLevel
    legs: list[LegEvaluation]
    connections: list[ConnectionBreakdown]
    triggered_by_leg_id: str | None
    triggered_by_leg_order: int | None
    broken_connections_count: int
    impact_summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def evaluate_trip_buffers(raw_legs: list[dict[str, Any]]) -> TripEvaluation:
    """
    Deterministic UTC connection buffer and domino cascade calculator.
    Input: list of trip_legs dicts (from Supabase or unit tests).
    Output: TripEvaluation with updated estimated_arr_utc, buffer_to_next_mins,
            per-leg statuses, connection math breakdowns, and cascade summary.
    """
    if not raw_legs:
        return TripEvaluation(
            overall_status="GREEN",
            legs=[],
            connections=[],
            triggered_by_leg_id=None,
            triggered_by_leg_order=None,
            broken_connections_count=0,
            impact_summary="No travel legs in trip.",
        )

    # Sort chronologically by scheduled_dep_utc so calculations are always order-safe
    sorted_legs = sorted(
        raw_legs,
        key=lambda item: (
            parse_utc_iso(item["scheduled_dep_utc"]),
            int(item.get("leg_order") or 0),
        ),
    )

    n = len(sorted_legs)
    dep_dts = [parse_utc_iso(leg["scheduled_dep_utc"]) for leg in sorted_legs]
    arr_dts = [parse_utc_iso(leg["scheduled_arr_utc"]) for leg in sorted_legs]
    delays = [max(0, int(leg.get("delay_minutes") or 0)) for leg in sorted_legs]
    est_arr_dts = [arr_dts[i] + timedelta(minutes=delays[i]) for i in range(n)]

    connections: list[ConnectionBreakdown] = []
    buffers_to_next: list[int | None] = [None] * n
    leg_statuses: list[StatusLevel] = ["GREEN"] * n
    cascade_flags: list[bool] = [False] * n
    reasons: list[str] = ["On track."] * n

    triggered_by_leg_id: str | None = None
    triggered_by_leg_order: int | None = None
    broken_count = 0
    transit_broken_count = 0
    upstream_broken = False
    root_broken_service: str | None = None

    # Pass 1: Evaluate each consecutive connection (Leg i -> Leg i+1)
    for i in range(n - 1):
        curr_leg = sorted_legs[i]
        next_leg = sorted_legs[i + 1]
        curr_order = i + 1
        next_order = i + 2
        next_is_hotel = str(next_leg.get("mode", "")).strip().lower() == "hotel"

        est = estimate_transfer(
            arrival_code=curr_leg["destination_code"],
            next_origin_code=next_leg["origin_code"],
            prev_mode=curr_leg["mode"],
            next_mode=next_leg["mode"],
            explicit_cutoff_mins=next_leg.get("checkin_cutoff_mins"),
        )

        raw_gap_mins = int((dep_dts[i + 1] - est_arr_dts[i]).total_seconds() // 60)
        net_buffer_mins = raw_gap_mins - est.total_required_mins
        buffers_to_next[i] = net_buffer_mins

        if net_buffer_mins < 0:
            conn_status: StatusLevel = "RED"
            broken_count += 1
            if triggered_by_leg_order is None:
                triggered_by_leg_id = curr_leg.get("id")
                triggered_by_leg_order = curr_order
                root_broken_service = curr_leg["service_number"]

            shortfall = abs(net_buffer_mins)

            if next_is_hotel:
                # Delayed incoming ride breaking hotel cutoff -> RED; on-time rebooked ride -> YELLOW
                incoming_status: StatusLevel = "RED" if delays[i] > 0 else "YELLOW"
                leg_statuses[i] = _worst_status(leg_statuses[i], incoming_status)
                reasons[i] = (
                    f"Reaches {next_leg['service_number']} {shortfall} mins past check-in cutoff "
                    f"(after {est.transfer_mins}m transfer) — notify hotel to hold your room."
                )
                leg_statuses[i + 1] = _worst_status(leg_statuses[i + 1], "RED")
                cascade_flags[i + 1] = True
                reasons[i + 1] = (
                    f"Late check-in risk: arriving ~{shortfall} mins past cutoff from "
                    f"{curr_leg['service_number']} — send a room-hold notice."
                )
            else:
                transit_broken_count += 1
                leg_statuses[i] = _worst_status(leg_statuses[i], "RED")
                reasons[i] = (
                    f"Breaks connection to {next_leg['service_number']} "
                    f"(short by {shortfall} mins after {est.transfer_mins}m transfer + {est.cutoff_mins}m cutoff)."
                )
                leg_statuses[i + 1] = _worst_status(leg_statuses[i + 1], "RED")
                cascade_flags[i + 1] = True
                reasons[i + 1] = (
                    f"Missed connection from {curr_leg['service_number']} (short by {shortfall} mins)."
                )

            upstream_broken = True

        elif net_buffer_mins < SAFE_BUFFER_THRESHOLD_MINS:
            conn_status = "YELLOW"
            leg_statuses[i] = _worst_status(leg_statuses[i], "YELLOW")
            if reasons[i] == "On track.":
                reasons[i] = (
                    f"Tight connection to {next_leg['service_number']} "
                    f"(only {net_buffer_mins} mins spare buffer)."
                )
            leg_statuses[i + 1] = _worst_status(leg_statuses[i + 1], "YELLOW")
            if reasons[i + 1] == "On track.":
                reasons[i + 1] = (
                    f"Tight arrival margin from {curr_leg['service_number']} "
                    f"({net_buffer_mins} mins buffer)."
                )
        else:
            conn_status = "GREEN"
            if reasons[i] == "On track.":
                reasons[i] = (
                    f"Safe connection to {next_leg['service_number']} "
                    f"(+{net_buffer_mins} mins buffer)."
                )

        # Propagate cascade risk to any further downstream leg once an earlier leg breaks
        if upstream_broken and not cascade_flags[i + 1]:
            cascade_flags[i + 1] = True
            leg_statuses[i + 1] = _worst_status(leg_statuses[i + 1], "YELLOW")
            reasons[i + 1] = (
                f"Downstream leg at risk due to broken upstream connection from {root_broken_service}."
            )

        connections.append(
            ConnectionBreakdown(
                from_leg_order=curr_order,
                to_leg_order=next_order,
                from_service=curr_leg["service_number"],
                to_service=next_leg["service_number"],
                from_code=est.from_code,
                to_code=est.to_code,
                raw_gap_mins=raw_gap_mins,
                transfer_mins=est.transfer_mins,
                cutoff_mins=est.cutoff_mins,
                total_required_mins=est.total_required_mins,
                net_buffer_mins=net_buffer_mins,
                status=conn_status,
                notes=est.notes,
            )
        )

    # Pass 2: Handle delay warning on the final / standalone leg when no next leg exists
    last_idx = n - 1
    if delays[last_idx] >= STANDALONE_DELAY_WARNING_MINS and leg_statuses[last_idx] == "GREEN":
        leg_statuses[last_idx] = "YELLOW"
        reasons[last_idx] = f"Delayed by {delays[last_idx]} mins."

    evaluations: list[LegEvaluation] = []
    overall_status: StatusLevel = "GREEN"
    for i, leg in enumerate(sorted_legs):
        overall_status = _worst_status(overall_status, leg_statuses[i])
        evaluations.append(
            LegEvaluation(
                leg_id=leg.get("id"),
                leg_order=i + 1,
                service_number=leg["service_number"],
                mode=leg["mode"],
                delay_minutes=delays[i],
                estimated_arr_utc=est_arr_dts[i].isoformat(),
                buffer_to_next_mins=buffers_to_next[i],
                leg_status=leg_statuses[i],
                cascade_impacted=cascade_flags[i],
                status_reason=reasons[i],
            )
        )

    if overall_status == "RED":
        impacted_services = [e.service_number for e in evaluations if e.cascade_impacted]
        if transit_broken_count == 0 and broken_count > 0:
            impact_summary = (
                f"Late hotel check-in risk after {root_broken_service}: "
                f"arriving past cutoff for {', '.join(impacted_services)} — notify hotel to hold your room."
            )
        else:
            impact_summary = (
                f"Disruption on {root_broken_service} broke {broken_count} connection(s); "
                f"downstream impacted leg(s): {', '.join(impacted_services)}."
            )
    elif overall_status == "YELLOW":
        tight_legs = [e.service_number for e in evaluations if e.leg_status == "YELLOW"]
        impact_summary = f"Tight buffer or delay warning affecting: {', '.join(tight_legs)}."
    else:
        impact_summary = "All connections have safe transfer buffers (30+ mins)."

    return TripEvaluation(
        overall_status=overall_status,
        legs=evaluations,
        connections=connections,
        triggered_by_leg_id=triggered_by_leg_id,
        triggered_by_leg_order=triggered_by_leg_order,
        broken_connections_count=broken_count,
        impact_summary=impact_summary,
    )