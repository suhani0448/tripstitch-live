import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.buffer_engine import evaluate_trip_buffers, parse_utc_iso


def _sample_jaipur_delhi_kochi_legs(train_delay: int = 0, flight_delay: int = 0) -> list[dict]:
    return [
        {
            "id": "leg-1",
            "leg_order": 1,
            "mode": "train",
            "carrier_name": "Indian Railways",
            "service_number": "12015",
            "origin_code": "JP",
            "destination_code": "NDLS",
            # 06:00 IST -> 10:30 IST
            "scheduled_dep_utc": "2026-12-20T00:30:00+00:00",
            "scheduled_arr_utc": "2026-12-20T05:00:00+00:00",
            "delay_minutes": train_delay,
        },
        {
            "id": "leg-2",
            "leg_order": 2,
            "mode": "flight",
            "carrier_name": "IndiGo",
            "service_number": "6E-204",
            "origin_code": "DEL-T1",
            "destination_code": "COK",
            # 14:00 IST -> 17:15 IST
            "scheduled_dep_utc": "2026-12-20T08:30:00+00:00",
            "scheduled_arr_utc": "2026-12-20T11:45:00+00:00",
            "delay_minutes": flight_delay,
        },
        {
            "id": "leg-3",
            "leg_order": 3,
            "mode": "hotel",
            "carrier_name": "Kochi Transit Hotel",
            "service_number": "HTL-COK-DELUXE",
            "origin_code": "COK",
            "destination_code": "COK",
            # 20:00 IST check-in cutoff -> 11:00 IST check-out
            "scheduled_dep_utc": "2026-12-20T14:30:00+00:00",
            "scheduled_arr_utc": "2026-12-21T05:30:00+00:00",
            "delay_minutes": 0,
        },
    ]


def test_healthy_jaipur_delhi_kochi_trip_is_all_green():
    result = evaluate_trip_buffers(_sample_jaipur_delhi_kochi_legs())

    assert result.overall_status == "GREEN"
    assert result.broken_connections_count == 0
    assert result.triggered_by_leg_id is None
    # Train->Flight: 210m gap - (65m transfer + 60m cutoff) = +85m
    assert result.legs[0].buffer_to_next_mins == 85
    # Flight->Hotel: 165m gap - (45m transfer + 0m cutoff) = +120m
    assert result.legs[1].buffer_to_next_mins == 120
    assert result.legs[2].buffer_to_next_mins is None
    assert [leg.leg_status for leg in result.legs] == ["GREEN", "GREEN", "GREEN"]


def test_tight_connection_triggers_yellow_without_breaking_downstream():
    # +65m delay leaves +20m spare buffer (0 <= 20 < 30 -> YELLOW)
    result = evaluate_trip_buffers(_sample_jaipur_delhi_kochi_legs(train_delay=65))

    assert result.overall_status == "YELLOW"
    assert result.broken_connections_count == 0
    assert result.triggered_by_leg_id is None
    assert result.legs[0].buffer_to_next_mins == 20
    assert [leg.leg_status for leg in result.legs] == ["YELLOW", "YELLOW", "GREEN"]


def test_135_min_train_delay_triggers_red_domino_cascade():
    # +135m delay: 10:30 IST -> 12:45 IST (75m gap - 125m required = -50m -> RED)
    result = evaluate_trip_buffers(_sample_jaipur_delhi_kochi_legs(train_delay=135))

    assert result.overall_status == "RED"
    assert result.broken_connections_count == 1
    assert result.triggered_by_leg_id == "leg-1"
    assert result.triggered_by_leg_order == 1
    assert result.legs[0].estimated_arr_utc == "2026-12-20T07:15:00+00:00"
    assert result.legs[0].buffer_to_next_mins == -50
    assert [leg.leg_status for leg in result.legs] == ["RED", "RED", "YELLOW"]
    assert [leg.cascade_impacted for leg in result.legs] == [False, True, True]
    assert "6E-204" in result.impact_summary
    assert "HTL-COK-DELUXE" in result.impact_summary


def test_direct_flight_delay_breaks_hotel_late_checkin_cutoff():
    # +150m flight delay: 17:15 IST -> 19:45 IST (15m gap - 45m transfer = -30m -> RED)
    result = evaluate_trip_buffers(_sample_jaipur_delhi_kochi_legs(flight_delay=150))

    assert result.overall_status == "RED"
    assert result.triggered_by_leg_id == "leg-2"
    assert result.legs[0].leg_status == "GREEN"
    assert result.legs[1].leg_status == "RED"
    assert result.legs[1].buffer_to_next_mins == -30
    assert result.legs[2].leg_status == "RED"
    assert result.legs[2].cascade_impacted is True


def test_overnight_midnight_crossing_connection_uses_exact_utc_math():
    # Edge-case PDF 04: Train arrives 23:45 IST Dec 22 -> Flight departs 01:30 IST Dec 23
    # Raw gap = 105 mins; NDLS -> DEL-T3 requires 55m transfer + 60m cutoff = 115m -> -10m (RED)
    overnight_legs = [
        {
            "id": "night-train",
            "leg_order": 1,
            "mode": "train",
            "service_number": "12951",
            "origin_code": "KOTA",
            "destination_code": "NDLS",
            "scheduled_dep_utc": "2026-12-22T12:40:00+00:00",
            "scheduled_arr_utc": "2026-12-22T18:15:00+00:00",
            "delay_minutes": 0,
        },
        {
            "id": "redeye-flight",
            "leg_order": 2,
            "mode": "flight",
            "service_number": "AI-805",
            "origin_code": "DEL-T3",
            "destination_code": "BLR",
            "scheduled_dep_utc": "2026-12-22T20:00:00+00:00",
            "scheduled_arr_utc": "2026-12-22T22:45:00+00:00",
            "delay_minutes": 0,
        },
    ]
    result = evaluate_trip_buffers(overnight_legs)

    assert result.connections[0].raw_gap_mins == 105
    assert result.connections[0].total_required_mins == 115
    assert result.connections[0].net_buffer_mins == -10
    assert result.overall_status == "RED"
    assert result.triggered_by_leg_id == "night-train"


def test_python_310_utc_parser_handles_z_suffix_and_fractional_seconds():
    dt_z = parse_utc_iso("2026-12-20T05:00:00Z")
    dt_pg_short_frac = parse_utc_iso("2026-12-20T05:00:00.5+00:00")
    dt_pg_five_frac = parse_utc_iso("2026-12-20T05:00:00.12345+00:00")

    assert dt_z.isoformat() == "2026-12-20T05:00:00+00:00"
    assert dt_pg_short_frac.microsecond == 500000
    assert dt_pg_five_frac.microsecond == 123450


def test_empty_and_single_leg_trips_evaluate_cleanly():
    empty_res = evaluate_trip_buffers([])
    assert empty_res.overall_status == "GREEN"
    assert empty_res.legs == []

    single_delayed = evaluate_trip_buffers(
        [
            {
                "id": "solo-1",
                "leg_order": 1,
                "mode": "flight",
                "service_number": "6E-101",
                "origin_code": "DEL-T1",
                "destination_code": "BOM-T2",
                "scheduled_dep_utc": "2026-12-20T08:00:00+00:00",
                "scheduled_arr_utc": "2026-12-20T10:15:00+00:00",
                "delay_minutes": 45,
            }
        ]
    )
    assert single_delayed.overall_status == "YELLOW"
    assert single_delayed.legs[0].buffer_to_next_mins is None
    assert single_delayed.legs[0].estimated_arr_utc == "2026-12-20T11:00:00+00:00"
