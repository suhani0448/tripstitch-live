import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.fast_help_kit import build_fast_help_kit, enrich_plan_with_fast_help_kit


def _demo_legs() -> list[dict]:
    return [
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


def test_fast_help_kit_indigo_and_hotel_channels_enforce_zero_pnr():
    plan = {
        "id": "plan-1",
        "backup_options": [
            {
                "option_id": "opt-1",
                "mode": "flight",
                "carrier_name": "IndiGo",
                "service_number": "6E-512",
                "origin_code": "DEL-T1",
                "destination_code": "COK",
                "departure_local": "2026-12-20T16:45",
                "arrival_local": "2026-12-20T20:00",
            }
        ],
        "email_drafts": [
            {
                "target_leg_service": "6E-204",
                "recipient_name": "IndiGo Support",
                "recipient_email": "customer.relations@goindigo.in",
                "subject": "Missed Connection Assistance for 6E-204",
                "body": "Hello IndiGo, please assist. [INSERT YOUR PNR HERE] [INSERT PASSENGER NAME]",
                "draft_type": "grounded_policy_request",
                "grounded_in_policy": True,
                "cited_policy": "IndiGo (missed_connection)",
            },
            {
                "target_leg_service": "HTL-COK-DELUXE",
                "recipient_name": "Kochi Transit Hotel Front Desk",
                "recipient_email": "frontdesk@kochitransithotel.example.com",
                "subject": "Late Check-In Hold for HTL-COK-DELUXE",
                "body": "Hello Front Desk, please hold my room. [INSERT YOUR PNR HERE] [INSERT PASSENGER NAME]",
                "draft_type": "late_checkin_notice",
                "grounded_in_policy": True,
                "cited_policy": "Kochi Transit Hotel (late_checkin)",
            },
        ],
    }

    kit = build_fast_help_kit(plan=plan, legs=_demo_legs())
    assert len(kit) == 2

    # 1. IndiGo item
    indigo = kit[0]
    assert indigo["portal"]["url"] == "https://www.goindigo.in/plan-b.html"
    assert indigo["whatsapp"]["url"].startswith("https://wa.me/917065145858?text=")
    assert "[INSERT YOUR PNR HERE]" in indigo["whatsapp"]["message"]
    assert "[INSERT PASSENGER NAME]" in indigo["whatsapp"]["message"]
    assert indigo["call_script"]["tel_href"] == "tel:+911246173838"
    assert len(indigo["call_script"]["bullets"]) == 3
    assert "6E-512" in indigo["call_script"]["bullets"][1]["text"]
    assert "IndiGo (missed_connection)" in indigo["call_script"]["bullets"][2]["text"]

    # 2. Hotel item
    hotel = kit[1]
    assert "google.com/maps/search" in hotel["portal"]["url"]
    assert hotel["whatsapp"]["url"].startswith("https://wa.me/?text=")
    assert "[INSERT YOUR PNR HERE]" in hotel["whatsapp"]["message"]
    assert "no-show" in hotel["whatsapp"]["message"].lower()


def test_fast_help_kit_air_india_and_railways_official_channels():
    legs = [
        {
            "leg_order": 1,
            "mode": "train",
            "carrier_name": "Indian Railways",
            "service_number": "12015",
            "origin_code": "JP",
            "destination_code": "NDLS",
            "delay_minutes": 0,
        },
        {
            "leg_order": 2,
            "mode": "flight",
            "carrier_name": "Air India",
            "service_number": "AI-467",
            "origin_code": "DEL-T3",
            "destination_code": "COK",
            "delay_minutes": 0,
        },
    ]
    plan = {
        "backup_options": [],
        "email_drafts": [
            {
                "target_leg_service": "AI-467",
                "recipient_name": "Air India Support",
                "recipient_email": None,
                "subject": "Rebooking Help for AI-467",
                "body": "Please help. [INSERT YOUR PNR HERE] [INSERT PASSENGER NAME]",
                "draft_type": "neutral_inquiry",
                "grounded_in_policy": False,
                "cited_policy": None,
            },
            {
                "target_leg_service": "12015",
                "recipient_name": "Indian Railways",
                "recipient_email": None,
                "subject": "Train Delay Help 12015",
                "body": "Please help. [INSERT YOUR PNR HERE] [INSERT PASSENGER NAME]",
                "draft_type": "neutral_inquiry",
                "grounded_in_policy": False,
                "cited_policy": None,
            },
        ],
    }

    kit = build_fast_help_kit(plan=plan, legs=legs)
    ai_item, rail_item = kit[0], kit[1]

    assert ai_item["portal"]["url"] == "https://www.airindia.com/in/en/manage.html"
    assert ai_item["whatsapp"]["url"].startswith("https://wa.me/919667034444?text=")
    assert ai_item["call_script"]["tel_href"] == "tel:+911169329333"
    assert "no automatic fee waiver assumed" in ai_item["call_script"]["bullets"][2]["text"].lower()

    assert rail_item["portal"]["url"] == "https://railmadad.indianrailways.gov.in/"
    assert rail_item["call_script"]["tel_href"] == "tel:139"


def test_fast_help_kit_handles_hotel_hold_plan_with_empty_email_drafts():
    legs = _demo_legs()
    legs[1]["service_number"] = "6E-512"
    plan = {
        "id": "plan-hotel-only",
        "backup_options": [
            {
                "option_id": "hotel-hold-1",
                "mode": "hotel",
                "carrier_name": "Kochi Transit Hotel",
                "service_number": "HTL-COK-DELUXE",
                "origin_code": "COK",
                "destination_code": "COK",
                "departure_local": "2026-12-20T21:30",
                "arrival_local": "2026-12-21T11:00",
            }
        ],
        "email_drafts": [],
    }
    evaluation = {
        "connections": [
            {"from_leg_order": 1, "to_leg_order": 2, "status": "GREEN"},
            {"from_leg_order": 2, "to_leg_order": 3, "status": "RED"},
        ]
    }

    enriched = enrich_plan_with_fast_help_kit(plan=plan, legs=legs, evaluation=evaluation)
    assert enriched is not None
    kit = enriched["fast_help_kit"]
    assert len(kit) == 1
    assert kit[0]["mode"] == "hotel"
    assert "21:30 IST" in kit[0]["whatsapp"]["message"]
    assert "21:30 IST" in kit[0]["call_script"]["bullets"][1]["text"]
    assert kit[0]["email"] is None