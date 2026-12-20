import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.transfer_matrix import estimate_transfer


def test_exact_hub_matrix_rail_to_flight():
    est = estimate_transfer("ndls", "del-t1", prev_mode="train", next_mode="flight")
    assert est.transfer_mins == 65
    assert est.cutoff_mins == 60
    assert est.total_required_mins == 125
    assert est.source == "hub_matrix"


def test_overnight_ndls_to_del_t3_matrix_lookup():
    est = estimate_transfer("NDLS", "DEL-T3", prev_mode="train", next_mode="flight")
    assert est.transfer_mins == 55
    assert est.cutoff_mins == 60
    assert est.total_required_mins == 115
    assert est.source == "hub_matrix"


def test_reverse_hub_pair_lookup_works_symmetrically():
    est = estimate_transfer("DEL-T1", "NDLS", prev_mode="flight", next_mode="train")
    assert est.transfer_mins == 65
    assert est.cutoff_mins == 20
    assert est.total_required_mins == 85
    assert est.source == "hub_matrix_reverse"


def test_flight_to_hotel_same_city_accounts_for_baggage_and_zero_hotel_cutoff():
    est = estimate_transfer("COK", "COK", prev_mode="flight", next_mode="hotel")
    assert est.transfer_mins == 45
    assert est.cutoff_mins == 0
    assert est.total_required_mins == 45
    assert est.source == "same_city_flight_to_hotel"


def test_same_terminal_vs_inter_terminal_flight_transfers():
    same_term = estimate_transfer("DEL-T1", "DEL-T1", prev_mode="flight", next_mode="flight")
    inter_term = estimate_transfer("MAA-T1", "MAA-T2", prev_mode="flight", next_mode="flight")

    assert same_term.transfer_mins == 30
    assert same_term.source == "same_terminal_flight"
    assert inter_term.transfer_mins == 35
    assert inter_term.source == "inter_terminal_default"


def test_explicit_cutoff_override_and_unknown_hub_fallback():
    est = estimate_transfer(
        "UDR",
        "JAI",
        prev_mode="bus",
        next_mode="flight",
        explicit_cutoff_mins=90,
    )
    assert est.transfer_mins == 60
    assert est.cutoff_mins == 90
    assert est.total_required_mins == 150
    assert est.source == "default_fallback"
