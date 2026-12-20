import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

import pytest
from pydantic import ValidationError
from app.models.recovery import EmailDraft, RecoveryPlanOutput
from app.services import policy_search
from app.services.backup_routes import find_catchable_backups


def test_recovery_schemas_validate_cleanly_and_forbid_extra_fields():
    draft = EmailDraft(
        target_leg_service="6E-204",
        recipient_name="IndiGo Customer Relations",
        recipient_email="customer.relations@goindigo.in",
        subject="Urgent: Same-Day Rebooking Request for Flight 6E-204 (Weather Delay)",
        body=(
            "Hello IndiGo Team, my incoming train 12015 is delayed by 135 minutes due to fog. "
            "Booking PNR: [INSERT YOUR PNR HERE], Passenger: [INSERT PASSENGER NAME]. "
            "Please advise on same-day rebooking onto flight 6E-512."
        ),
        draft_type="grounded_policy_request",
        grounded_in_policy=True,
        cited_policy="IndiGo (weather_delay)",
    )
    plan = RecoveryPlanOutput(
        impact_summary="Train 12015 delayed 135 mins; breaks IndiGo 6E-204 connection.",
        recommended_action="Rebook onto IndiGo 6E-512 (16:45 IST) and notify Kochi Transit Hotel.",
        email_drafts=[draft],
    )
    assert plan.email_drafts[0].recipient_email == "customer.relations@goindigo.in"

    with pytest.raises(ValidationError):
        EmailDraft(
            target_leg_service="6E-204",
            recipient_name="IndiGo",
            subject="Valid Subject Line",
            body="This is a valid email body that is more than twenty characters long.",
            draft_type="neutral_inquiry",
            grounded_in_policy=False,
            unexpected_field="should_fail",
        )


def test_backup_routes_filters_out_uncatchable_flight_and_flags_late_hotel():
    # Train arrives 12:45 IST (07:15 UTC). NDLS -> DEL-T1 needs 65m + 60m = 125m -> earliest catchable is 14:50 IST.
    # Therefore 6E-218 (14:30 IST) MUST be filtered out; 6E-512 (16:45 IST) & AI-467 (18:30 IST) stay!
    delayed_train = {
        "mode": "train",
        "carrier_name": "Indian Railways",
        "service_number": "12015",
        "origin_code": "JP",
        "destination_code": "NDLS",
        "scheduled_dep_utc": "2026-12-20T00:30:00+00:00",
        "scheduled_arr_utc": "2026-12-20T05:00:00+00:00",
        "estimated_arr_utc": "2026-12-20T07:15:00+00:00",
    }
    missed_flight = {
        "mode": "flight",
        "carrier_name": "IndiGo",
        "service_number": "6E-204",
        "origin_code": "DEL-T1",
        "destination_code": "COK",
        "scheduled_dep_utc": "2026-12-20T08:30:00+00:00",
        "scheduled_arr_utc": "2026-12-20T11:45:00+00:00",
    }
    hotel_leg = {
        "mode": "hotel",
        "carrier_name": "Kochi Transit Hotel",
        "service_number": "HTL-COK-DELUXE",
        "origin_code": "COK",
        "destination_code": "COK",
        "scheduled_dep_utc": "2026-12-20T14:30:00+00:00",  # 20:00 IST cutoff
        "scheduled_arr_utc": "2026-12-21T05:30:00+00:00",
    }

    options = find_catchable_backups(delayed_train, missed_flight, downstream_legs=[hotel_leg])
    service_numbers = [opt.service_number for opt in options]

    assert "6E-218" not in service_numbers  # 14:30 IST is impossible to catch
    assert service_numbers[0] == "6E-512"   # 16:45 IST has +115m catch buffer
    assert options[0].catch_buffer_mins == 115
    assert "late check-in notice" in options[0].downstream_note.lower()
    assert "AI-467" in service_numbers


def test_backup_routes_uses_honest_fallback_for_unmapped_corridor():
    delayed_bus = {
        "mode": "bus",
        "carrier_name": "State Express",
        "service_number": "BUS-99",
        "origin_code": "UDR",
        "destination_code": "AMD",
        "scheduled_arr_utc": "2026-12-20T08:00:00+00:00",
        "estimated_arr_utc": "2026-12-20T10:00:00+00:00",
    }
    missed_flight = {
        "mode": "flight",
        "carrier_name": "SpiceJet",
        "service_number": "SG-404",
        "origin_code": "AMD",
        "destination_code": "GOI",
        "scheduled_dep_utc": "2026-12-20T10:30:00+00:00",
        "scheduled_arr_utc": "2026-12-20T12:15:00+00:00",
    }

    options = find_catchable_backups(delayed_bus, missed_flight)
    assert len(options) == 1
    assert options[0].is_catalog_verified is False
    assert options[0].service_number == "NEXT-AVAILABLE"


def test_policy_search_grounded_vs_ungrounded_fallback(monkeypatch):
    monkeypatch.setattr(policy_search, "embed_query", lambda q: [0.1] * 768)

    class FakeRPC:
        def __init__(self, rows):
            self.rows = rows

        def execute(self):
            return type("Res", (), {"data": self.rows})()

    class FakeSB:
        def __init__(self, rows):
            self.rows = rows

        def rpc(self, fn_name, params):
            assert fn_name == "match_policy_chunks"
            return FakeRPC(self.rows)

    hit = policy_search.search_carrier_policies(
        operator_name="IndiGo",
        mode="flight",
        disruption_context="Saver Fare missed flight due to fog",
        client=FakeSB(
            [
                {
                    "operator_name": "IndiGo",
                    "mode": "flight",
                    "policy_category": "weather_delay",
                    "content": "Contact IndiGo before departure for same-day rebooking.",
                    "similarity": 0.8123,
                }
            ]
        ),
    )
    assert hit.grounded is True
    assert len(hit.citations) == 1
    assert hit.fallback_notice is None

    miss = policy_search.search_carrier_policies(
        operator_name="Royal Sleeper Bus",
        mode="bus",
        disruption_context="Bus missed due to traffic",
        client=FakeSB([]),
    )
    assert miss.grounded is False
    assert miss.citations == []
    assert miss.fallback_notice is not None
