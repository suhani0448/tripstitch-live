import os
import sys
from pathlib import Path

os.environ["HF_HUB_DISABLE_SYMLINKS_WARNING"] = "true"

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.backup_routes import find_catchable_backups
from app.services.policy_search import search_carrier_policies


def verify_recovery_tools_live() -> None:
    # 1. Grounded flight policy lookup
    indigo = search_carrier_policies(
        operator_name="IndiGo",
        mode="flight",
        disruption_context="Saver Fare missed flight connection because incoming train was delayed by winter fog",
    )
    assert indigo.grounded is True and indigo.citations[0].operator_name == "IndiGo"
    print(
        f"[1/4] Grounded Flight Policy -> {indigo.citations[0].operator_name} "
        f"({indigo.citations[0].policy_category}) | similarity={indigo.citations[0].similarity}"
    )

    # 2. Grounded hotel late check-in lookup
    hotel = search_carrier_policies(
        operator_name="Kochi Transit Hotel",
        mode="hotel",
        disruption_context="Prepaid room arriving after 20:00 IST check-in cutoff due to flight rebooking",
    )
    assert hotel.grounded is True and hotel.citations[0].operator_name == "Kochi Transit Hotel"
    print(
        f"[2/4] Grounded Hotel Policy  -> {hotel.citations[0].operator_name} "
        f"({hotel.citations[0].policy_category}) | similarity={hotel.citations[0].similarity}"
    )

    # 3. Anti-hallucination ungrounded bus operator check
    bus = search_carrier_policies(
        operator_name="Royal Rajasthan Bus",
        mode="bus",
        disruption_context="Sleeper bus missed due to highway traffic",
    )
    assert bus.grounded is False and bus.fallback_notice is not None
    print("[3/4] Anti-Hallucination Guard -> grounded=False for unindexed bus operator.")

    # 4. Deterministic backup route finder for +135m Jaipur -> Delhi -> Kochi disruption
    backups = find_catchable_backups(
        delayed_prev_leg={
            "mode": "train",
            "carrier_name": "Indian Railways",
            "service_number": "12015",
            "origin_code": "JP",
            "destination_code": "NDLS",
            "scheduled_arr_utc": "2026-12-20T05:00:00+00:00",
            "estimated_arr_utc": "2026-12-20T07:15:00+00:00",
        },
        missed_leg={
            "mode": "flight",
            "carrier_name": "IndiGo",
            "service_number": "6E-204",
            "origin_code": "DEL-T1",
            "destination_code": "COK",
            "scheduled_dep_utc": "2026-12-20T08:30:00+00:00",
            "scheduled_arr_utc": "2026-12-20T11:45:00+00:00",
        },
        downstream_legs=[
            {
                "mode": "hotel",
                "carrier_name": "Kochi Transit Hotel",
                "service_number": "HTL-COK-DELUXE",
                "origin_code": "COK",
                "destination_code": "COK",
                "scheduled_dep_utc": "2026-12-20T14:30:00+00:00",
                "scheduled_arr_utc": "2026-12-21T05:30:00+00:00",
            }
        ],
    )
    assert len(backups) == 3
    assert backups[0].service_number == "6E-512"
    print(f"[4/4] Found {len(backups)} mathematically catchable backup flights:")
    for opt in backups:
        print(
            f"      - {opt.carrier_name} {opt.service_number} ({opt.origin_code} -> {opt.destination_code}) "
            f"{opt.departure_local} -> {opt.arrival_local} | buffer=+{opt.catch_buffer_mins}m | {opt.downstream_note}"
        )
    print("LIVE RECOVERY TOOLS VERIFIED SUCCESSFULLY.")


if __name__ == "__main__":
    verify_recovery_tools_live()
