import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.rights_and_checklist import (
    AIRSEWA_URL,
    RAILMADAD_URL,
    build_action_checklist,
    build_passenger_rights,
    enrich_plan_with_guidance,
)


def test_self_transfer_train_to_flight_gives_honest_rights_and_ordered_checklist():
    legs = [
        {
            "id": "leg-1",
            "leg_order": 1,
            "mode": "train",
            "carrier_name": "Indian Railways",
            "service_number": "12015",
            "origin_code": "JP",
            "destination_code": "NDLS",
            "delay_minutes": 135,
        },
        {
            "id": "leg-2",
            "leg_order": 2,
            "mode": "flight",
            "carrier_name": "IndiGo",
            "service_number": "6E-204",
            "origin_code": "DEL-T1",
            "destination_code": "COK",
            "delay_minutes": 0,
        },
        {
            "id": "leg-3",
            "leg_order": 3,
            "mode": "hotel",
            "carrier_name": "Kochi Transit Hotel",
            "service_number": "HTL-COK-DELUXE",
            "origin_code": "COK",
            "destination_code": "COK",
            "delay_minutes": 0,
        },
    ]
    evaluation = {
        "connections": [
            {"from_leg_order": 1, "to_leg_order": 2, "status": "RED"},
            {"from_leg_order": 2, "to_leg_order": 3, "status": "GREEN"},
        ],
        "impact_summary": "Disruption on 12015 broke 1 connection.",
    }
    plan = {
        "id": "plan-1",
        "impact_summary": "Simulated dense winter fog delayed Train 12015.",
        "backup_options": [
            {
                "option_id": "opt-1",
                "mode": "flight",
                "carrier_name": "IndiGo",
                "service_number": "6E-512",
                "departure_local": "2026-12-20T16:45",
                "is_catalog_verified": True,
            }
        ],
    }

    steps = build_action_checklist(plan, legs, evaluation)
    rights = build_passenger_rights(plan, legs, evaluation)

    assert len(steps) == 5
    assert "6E-512" in steps[0]["title"]
    assert "Kochi Transit Hotel" in steps[3]["title"]
    assert any("Separate-Ticket Self-Transfer" == b["label"] for b in rights["badges"])
    assert any("Unused Airport Taxes Refundable" == b["label"] for b in rights["badges"])
    urls = {link["url"] for link in rights["escalation_links"]}
    assert AIRSEWA_URL in urls and RAILMADAD_URL in urls


def test_direct_flight_delay_evaluates_dgca_meals_refund_and_overnight_hotel():
    legs = [
        {
            "id": "leg-1",
            "leg_order": 1,
            "mode": "flight",
            "carrier_name": "IndiGo",
            "service_number": "6E-204",
            "origin_code": "DEL-T1",
            "destination_code": "BOM",
            "scheduled_dep_utc": "2026-12-20T16:00:00+00:00",  # 21:30 IST (overnight window)
            "scheduled_arr_utc": "2026-12-20T18:10:00+00:00",  # 130m block (<=2.5h -> 2h meal threshold)
            "delay_minutes": 390,  # 6.5 hours operational delay
        },
        {
            "id": "leg-2",
            "leg_order": 2,
            "mode": "hotel",
            "carrier_name": "Mumbai Airport Hotel",
            "service_number": "HTL-BOM-1",
            "origin_code": "BOM",
            "destination_code": "BOM",
            "delay_minutes": 0,
        },
    ]
    evaluation = {
        "connections": [{"from_leg_order": 1, "to_leg_order": 2, "status": "RED"}],
        "impact_summary": "Operational delay on 6E-204.",
    }
    plan = {"impact_summary": "Technical crew delay on 6E-204.", "backup_options": []}

    rights = build_passenger_rights(plan, legs, evaluation)
    badge_labels = {b["label"] for b in rights["badges"]}

    assert "Free Meals Eligible (DGCA)" in badge_labels
    assert "Full Refund or Alternate Flight" in badge_labels
    assert "Free Hotel + Transfers Eligible" in badge_labels
    assert rights["escalation_links"][0]["url"] == AIRSEWA_URL


def test_direct_flight_weather_delay_flags_extraordinary_circumstances_honestly():
    legs = [
        {
            "id": "leg-1",
            "leg_order": 1,
            "mode": "flight",
            "carrier_name": "IndiGo",
            "service_number": "6E-204",
            "scheduled_dep_utc": "2026-12-20T05:00:00+00:00",
            "scheduled_arr_utc": "2026-12-20T07:00:00+00:00",  # 120m block
            "delay_minutes": 150,
        }
    ]
    plan = {"impact_summary": "Dense winter fog delayed flight 6E-204.", "backup_options": []}
    rights = build_passenger_rights(plan, legs, {})
    assert any("Weather Delay" in b["label"] for b in rights["badges"])


def test_hotel_late_checkin_and_train_3hr_tdr_rules():
    hotel_legs = [
        {"id": "l1", "leg_order": 1, "mode": "flight", "carrier_name": "IndiGo", "service_number": "6E-512", "delay_minutes": 0},
        {"id": "l2", "leg_order": 2, "mode": "hotel", "carrier_name": "Kochi Transit Hotel", "service_number": "HTL-1", "delay_minutes": 0},
    ]
    hotel_eval = {"connections": [{"from_leg_order": 1, "to_leg_order": 2, "status": "RED"}]}
    hotel_plan = {
        "backup_options": [
            {"option_id": "hotel-hold-1", "mode": "hotel", "departure_local": "2026-12-20T21:30", "is_catalog_verified": True}
        ]
    }
    hotel_steps = build_action_checklist(hotel_plan, hotel_legs, hotel_eval)
    hotel_rights = build_passenger_rights(hotel_plan, hotel_legs, hotel_eval)
    assert len(hotel_steps) == 3
    assert "21:30 IST" in hotel_steps[0]["detail"]
    assert "Protect Your Prepaid Room" == hotel_rights["headline"]

    train_legs = [
        {"id": "t1", "leg_order": 1, "mode": "train", "carrier_name": "Indian Railways", "service_number": "12015", "delay_minutes": 195},
        {"id": "t2", "leg_order": 2, "mode": "flight", "carrier_name": "IndiGo", "service_number": "6E-204", "delay_minutes": 0},
    ]
    train_eval = {"connections": [{"from_leg_order": 1, "to_leg_order": 2, "status": "RED"}]}
    train_rights = build_passenger_rights({"backup_options": []}, train_legs, train_eval)
    assert any("IRCTC 3h+ TDR Full Refund Eligible" == b["label"] for b in train_rights["badges"])


def test_enrich_plan_with_guidance_handles_partial_mock_legs_safely():
    minimal_plan = {"id": "plan-mock"}
    enriched = enrich_plan_with_guidance(minimal_plan, legs=[{"id": "leg-1"}], evaluation={})
    assert enriched is not None
    assert isinstance(enriched["action_checklist"], list) and len(enriched["action_checklist"]) >= 1
    assert isinstance(enriched["passenger_rights"], dict)
    assert "rules" in enriched["passenger_rights"]