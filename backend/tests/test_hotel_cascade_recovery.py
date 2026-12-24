import sys
from pathlib import Path
from types import SimpleNamespace

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.backup_routes import find_catchable_backups
from app.services.buffer_engine import evaluate_trip_buffers
from app.services.recovery_repository import apply_backup_option_to_trip
from worker.app.agents import recovery_agent


class FakeQuery:
    def __init__(self, store: dict[str, list[dict]], table_name: str):
        self.store = store
        self.table_name = table_name
        self.op = "select"
        self.payload = None
        self.filters: list[tuple[str, object]] = []
        self.order_col: str | None = None
        self.order_desc = False
        self.limit_n: int | None = None

    def select(self, *_args):
        self.op = "select"
        return self

    def update(self, payload: dict):
        self.op = "update"
        self.payload = payload
        return self

    def eq(self, col: str, val: object):
        self.filters.append((col, val))
        return self

    def order(self, col: str, desc: bool = False):
        self.order_col = col
        self.order_desc = desc
        return self

    def limit(self, n: int):
        self.limit_n = n
        return self

    def _matches(self, row: dict) -> bool:
        return all(row.get(col) == val for col, val in self.filters)

    def execute(self):
        rows = self.store[self.table_name]
        if self.op == "select":
            matched = [dict(r) for r in rows if self._matches(r)]
            if self.order_col:
                matched.sort(key=lambda r: r.get(self.order_col) or "", reverse=self.order_desc)
            if self.limit_n is not None:
                matched = matched[: self.limit_n]
            return SimpleNamespace(data=matched)
        if self.op == "update":
            updated = []
            for r in rows:
                if self._matches(r):
                    r.update(self.payload)
                    updated.append(dict(r))
            return SimpleNamespace(data=updated)
        raise AssertionError(f"Unsupported op: {self.op}")


class FakeSupabase:
    def __init__(self, store: dict[str, list[dict]]):
        self.store = store

    def table(self, name: str) -> FakeQuery:
        return FakeQuery(self.store, name)


def _sample_post_flight_swap_legs() -> list[dict]:
    """Train 12015 (+135m) connects safely to 6E-512 (16:45->20:00 IST), which lands 45m past hotel cutoff."""
    return [
        {
            "id": "leg-1",
            "trip_id": "trip-cascade",
            "user_id": "user-1",
            "leg_order": 1,
            "mode": "train",
            "carrier_name": "Indian Railways",
            "service_number": "12015",
            "origin_code": "JP",
            "destination_code": "NDLS",
            "scheduled_dep_utc": "2026-12-20T00:30:00+00:00",  # 06:00 IST
            "scheduled_arr_utc": "2026-12-20T05:00:00+00:00",  # 10:30 IST
            "estimated_arr_utc": "2026-12-20T07:15:00+00:00",  # 12:45 IST
            "delay_minutes": 135,
            "support_email": "care@irctc.co.in",
        },
        {
            "id": "leg-2",
            "trip_id": "trip-cascade",
            "user_id": "user-1",
            "leg_order": 2,
            "mode": "flight",
            "carrier_name": "IndiGo",
            "service_number": "6E-512",
            "origin_code": "DEL-T1",
            "destination_code": "COK",
            "scheduled_dep_utc": "2026-12-20T11:15:00+00:00",  # 16:45 IST
            "scheduled_arr_utc": "2026-12-20T14:30:00+00:00",  # 20:00 IST
            "estimated_arr_utc": "2026-12-20T14:30:00+00:00",
            "delay_minutes": 0,
            "support_email": "customer.relations@goindigo.in",
        },
        {
            "id": "leg-3",
            "trip_id": "trip-cascade",
            "user_id": "user-1",
            "leg_order": 3,
            "mode": "hotel",
            "carrier_name": "Kochi Transit Hotel",
            "service_number": "HTL-COK-DELUXE",
            "origin_code": "COK",
            "destination_code": "COK",
            "scheduled_dep_utc": "2026-12-20T14:30:00+00:00",  # 20:00 IST cutoff
            "scheduled_arr_utc": "2026-12-21T05:30:00+00:00",  # 11:00 IST checkout
            "estimated_arr_utc": "2026-12-21T05:30:00+00:00",
            "delay_minutes": 0,
            "support_email": "frontdesk@kochitransithotel.example.com",
        },
    ]


def test_hotel_late_checkin_buffer_and_recovery_option():
    legs = _sample_post_flight_swap_legs()
    ev = evaluate_trip_buffers(legs)

    assert ev.overall_status == "RED"
    assert ev.triggered_by_leg_order == 2
    assert ev.legs[0].leg_status == "GREEN"   # Train -> 6E-512 healed (+115m)
    assert ev.legs[1].leg_status == "YELLOW"  # 6E-512 itself is valid; warns about hotel cutoff
    assert ev.legs[2].leg_status == "RED"     # Hotel check-in cutoff exceeded by 45m
    assert "Late hotel check-in risk" in ev.impact_summary

    options = find_catchable_backups(legs[1], legs[2])
    assert len(options) == 1
    opt = options[0]
    assert opt.option_id == "hotel-hold-1"
    assert opt.mode == "hotel"
    assert opt.is_catalog_verified is True
    assert opt.departure_local == "2026-12-20T21:30"
    assert opt.catch_buffer_mins == 45
    assert opt.booking_handoff is not None
    assert "Find Hotel Front Desk Contact" == opt.booking_handoff.primary_label


def test_recovery_agent_and_apply_hotel_hold_heal_trip_to_green(monkeypatch):
    legs = _sample_post_flight_swap_legs()
    ev = evaluate_trip_buffers(legs).to_dict()

    monkeypatch.setattr(
        recovery_agent,
        "search_carrier_policies",
        lambda operator_name, mode, disruption_context: SimpleNamespace(
            grounded=True,
            citations=[
                SimpleNamespace(
                    model_dump=lambda: {
                        "operator_name": "Kochi Transit Hotel",
                        "mode": "hotel",
                        "policy_category": "late_checkin",
                        "similarity": 0.91,
                        "excerpt": "Rooms are held past 20:00 IST once the front desk is notified.",
                    },
                    operator_name="Kochi Transit Hotel",
                    policy_category="late_checkin",
                )
            ],
            fallback_notice=None,
        ),
    )
    monkeypatch.setattr(
        recovery_agent,
        "generate_structured_json",
        lambda sys_p, usr_p: {
            "impact_summary": "Flight 6E-512 lands at 20:00 IST, reaching Kochi Transit Hotel around 20:45 IST past the 20:00 cutoff.",
            "recommended_action": "Send the room-hold notice to Kochi Transit Hotel front desk and extend your check-in cutoff to 21:30 IST.",
            "email_drafts": [
                {
                    "target_leg_service": "HTL-COK-DELUXE",
                    "recipient_name": "Kochi Transit Hotel Front Desk",
                    "recipient_email": "frontdesk@kochitransithotel.example.com",
                    "subject": "Late Check-In Request for HTL-COK-DELUXE (ETA 20:45 IST)",
                    "body": "Hello Front Desk, I will arrive around 20:45 IST on 6E-512. Please hold my room until 21:30 IST.",
                    "draft_type": "late_checkin_notice",
                    "grounded_in_policy": True,
                    "cited_policy": "Kochi Transit Hotel (late_checkin)",
                }
            ],
        },
    )

    plan = recovery_agent.run_recovery_agent(
        {"id": "trip-cascade", "user_id": "user-1", "legs": legs, "evaluation": ev}
    )
    assert plan is not None
    assert len(plan.backup_options) == 1
    assert plan.backup_options[0].option_id == "hotel-hold-1"
    assert plan.email_drafts[0].target_leg_service == "HTL-COK-DELUXE"
    assert plan.email_drafts[0].draft_type == "late_checkin_notice"
    assert "[INSERT YOUR PNR HERE]" in plan.email_drafts[0].body

    store = {
        "trips": [
            {"id": "trip-cascade", "user_id": "user-1", "title": "Cascade Demo", "overall_status": "RED"}
        ],
        "trip_legs": legs,
        "recovery_plans": [
            {
                "id": "plan-hotel-1",
                "trip_id": "trip-cascade",
                "triggered_by_leg_id": "leg-2",
                "is_resolved": False,
                "created_at": "2026-12-20T10:00:00+00:00",
                "backup_options": [opt.model_dump() for opt in plan.backup_options],
                "email_drafts": [d.model_dump() for d in plan.email_drafts],
            }
        ],
    }
    sb = FakeSupabase(store)

    applied = apply_backup_option_to_trip(
        user_id="user-1",
        trip_id="trip-cascade",
        option_id="hotel-hold-1",
        plan_id="plan-hotel-1",
        client=sb,
    )
    assert applied["trip"]["overall_status"] == "GREEN"
    assert store["recovery_plans"][0]["is_resolved"] is True
    assert store["trip_legs"][2]["support_email"] == "frontdesk@kochitransithotel.example.com"


def test_stale_hotel_fallback_auto_heals_and_clears_all_three_stops_to_green():
    legs = _sample_post_flight_swap_legs()
    store = {
        "trips": [
            {"id": "trip-cascade", "user_id": "user-1", "title": "Cascade Demo", "overall_status": "RED"}
        ],
        "trip_legs": legs,
        "recovery_plans": [
            {
                "id": "plan-stale-hotel",
                "trip_id": "trip-cascade",
                "triggered_by_leg_id": "leg-2",
                "is_resolved": False,
                "created_at": "2026-12-20T10:00:00+00:00",
                "backup_options": [
                    {
                        "option_id": "opt-manual-1",
                        "mode": "hotel",
                        "carrier_name": "Kochi Transit Hotel",
                        "service_number": "NEXT-AVAILABLE",
                        "origin_code": "COK",
                        "destination_code": "COK",
                        "departure_local": "2026-12-20T20:45",
                        "arrival_local": "2026-12-20T23:45",
                        "catch_buffer_mins": 0,
                        "is_catalog_verified": False,
                    }
                ],
                "email_drafts": [],
            }
        ],
    }
    sb = FakeSupabase(store)

    applied = apply_backup_option_to_trip(
        user_id="user-1",
        trip_id="trip-cascade",
        option_id="hotel-hold-1",
        plan_id="plan-stale-hotel",
        client=sb,
    )
    trip = applied["trip"]
    ev = trip["evaluation"]

    assert trip["overall_status"] == "GREEN"
    assert [leg["leg_status"] for leg in ev["legs"]] == ["GREEN", "GREEN", "GREEN"]
    assert ev["legs"][2]["cascade_impacted"] is False
    assert ev["connections"][1]["net_buffer_mins"] == 45
    assert ev["connections"][1]["status"] == "GREEN"
    assert store["trip_legs"][2]["scheduled_dep_utc"] == "2026-12-20T16:00:00+00:00"
