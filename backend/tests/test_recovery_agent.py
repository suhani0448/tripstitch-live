import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR))
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.models.recovery import PolicyCitation
from app.services.policy_search import PolicySearchResult
from worker.app.agents import recovery_agent
from worker.app.tasks import recovery_worker


def _sample_red_trip() -> dict:
    return {
        "id": "trip-demo-1",
        "user_id": "user-1",
        "overall_status": "RED",
        "legs": [
            {
                "id": "leg-1",
                "leg_order": 1,
                "mode": "train",
                "carrier_name": "Indian Railways",
                "service_number": "12015",
                "origin_code": "JP",
                "destination_code": "NDLS",
                "scheduled_dep_utc": "2026-12-20T00:30:00+00:00",
                "scheduled_arr_utc": "2026-12-20T05:00:00+00:00",
                "estimated_arr_utc": "2026-12-20T07:15:00+00:00",
                "delay_minutes": 135,
                "fare_tier": "AC Chair Car (CC)",
                "support_email": "care@irctc.co.in",
            },
            {
                "id": "leg-2",
                "leg_order": 2,
                "mode": "flight",
                "carrier_name": "IndiGo",
                "service_number": "6E-204",
                "origin_code": "DEL-T1",
                "destination_code": "COK",
                "scheduled_dep_utc": "2026-12-20T08:30:00+00:00",
                "scheduled_arr_utc": "2026-12-20T11:45:00+00:00",
                "estimated_arr_utc": "2026-12-20T11:45:00+00:00",
                "delay_minutes": 0,
                "fare_tier": "Saver Fare",
                "support_email": "customer.relations@goindigo.in",
            },
            {
                "id": "leg-3",
                "leg_order": 3,
                "mode": "hotel",
                "carrier_name": "Kochi Transit Hotel",
                "service_number": "HTL-COK-DELUXE",
                "origin_code": "COK",
                "destination_code": "COK",
                "scheduled_dep_utc": "2026-12-20T14:30:00+00:00",
                "scheduled_arr_utc": "2026-12-21T05:30:00+00:00",
                "estimated_arr_utc": "2026-12-21T05:30:00+00:00",
                "delay_minutes": 0,
                "fare_tier": "Prepaid Room Only",
                "support_email": "frontdesk@kochitransithotel.example.com",
            },
        ],
    }


def test_green_trip_exits_early_without_calling_rag_or_llm(monkeypatch):
    def should_not_run(*args, **kwargs):
        raise AssertionError("RAG/LLM must not run for a GREEN trip!")

    monkeypatch.setattr(recovery_agent, "search_carrier_policies", should_not_run)
    monkeypatch.setattr(recovery_agent, "generate_structured_json", should_not_run)

    green_trip = _sample_red_trip()
    green_trip["overall_status"] = "GREEN"
    green_trip["legs"][0]["delay_minutes"] = 0
    green_trip["legs"][0]["estimated_arr_utc"] = green_trip["legs"][0]["scheduled_arr_utc"]

    result = recovery_agent.run_recovery_agent(green_trip)
    assert result is None


def test_red_trip_runs_all_4_nodes_and_returns_grounded_plan(monkeypatch):
    def fake_policy_search(operator_name, mode, disruption_context, **kwargs):
        if mode == "flight":
            return PolicySearchResult(
                query="q",
                operator_name=operator_name,
                mode=mode,
                grounded=True,
                citations=[
                    PolicyCitation(
                        operator_name="IndiGo",
                        mode="flight",
                        policy_category="weather_delay",
                        similarity=0.84,
                        excerpt="Contact IndiGo before departure for same-day rebooking.",
                    )
                ],
            )
        return PolicySearchResult(
            query="q",
            operator_name=operator_name,
            mode=mode,
            grounded=True,
            citations=[
                PolicyCitation(
                    operator_name="Kochi Transit Hotel",
                    mode="hotel",
                    policy_category="late_checkin",
                    similarity=0.81,
                    excerpt="Email front desk before 20:00 IST to hold prepaid room past midnight.",
                )
            ],
        )

    def fake_llm(system_prompt, user_prompt):
        return {
            "impact_summary": "Train 12015 is delayed by 135 mins, breaking your connection to IndiGo 6E-204.",
            "recommended_action": "Request same-day rebooking onto IndiGo 6E-512 (16:45 IST) and alert Kochi Transit Hotel.",
            "email_drafts": [
                {
                    "target_leg_service": "6E-204",
                    "recipient_name": "IndiGo Customer Relations",
                    "recipient_email": "customer.relations@goindigo.in",
                    "subject": "Urgent: Same-Day Rebooking Request for Flight 6E-204",
                    "body": (
                        "Hello IndiGo Team, my train 12015 is delayed by 135 minutes due to fog. "
                        "PNR: [INSERT YOUR PNR HERE], Passenger: [INSERT PASSENGER NAME]. "
                        "Please assist with rebooking onto 6E-512."
                    ),
                    "draft_type": "grounded_policy_request",
                    "grounded_in_policy": True,
                    "cited_policy": "IndiGo (weather_delay)",
                },
                {
                    "target_leg_service": "HTL-COK-DELUXE",
                    "recipient_name": "Kochi Transit Hotel Front Desk",
                    "recipient_email": "frontdesk@kochitransithotel.example.com",
                    "subject": "Late Check-In Notice for Prepaid Reservation",
                    "body": (
                        "Hello Front Desk, due to flight rebooking I will arrive around 20:45 IST. "
                        "Please hold my prepaid room. Confirmation: [INSERT YOUR PNR HERE], "
                        "Guest: [INSERT PASSENGER NAME]."
                    ),
                    "draft_type": "late_checkin_notice",
                    "grounded_in_policy": True,
                    "cited_policy": "Kochi Transit Hotel (late_checkin)",
                },
            ],
        }

    monkeypatch.setattr(recovery_agent, "search_carrier_policies", fake_policy_search)
    monkeypatch.setattr(recovery_agent, "generate_structured_json", fake_llm)

    plan = recovery_agent.run_recovery_agent(_sample_red_trip())
    assert plan is not None
    assert [opt.service_number for opt in plan.backup_options] == ["6E-512", "AI-467", "QP-1519"]
    assert len(plan.email_drafts) == 2
    assert plan.email_drafts[0].grounded_in_policy is True
    assert plan.email_drafts[0].recipient_email == "customer.relations@goindigo.in"
    assert plan.email_drafts[1].draft_type == "late_checkin_notice"


def test_node_4_guardrails_block_hallucinated_policy_fake_email_and_missing_placeholders(monkeypatch):
    # Simulate an unindexed bus operator (grounded=False) where a rogue LLM tries to hallucinate
    monkeypatch.setattr(
        recovery_agent,
        "search_carrier_policies",
        lambda operator_name, mode, disruption_context, **kwargs: PolicySearchResult(
            query="q",
            operator_name=operator_name,
            mode=mode,
            grounded=False,
            citations=[],
            fallback_notice="No verified policy found.",
        ),
    )

    monkeypatch.setattr(
        recovery_agent,
        "generate_structured_json",
        lambda system_prompt, user_prompt: {
            "impact_summary": "Incoming train delay broke your bus connection.",
            "recommended_action": "Contact the bus operator for the next available departure.",
            "email_drafts": [
                {
                    "target_leg_service": "BUS-77",
                    "recipient_name": "Royal Bus Desk",
                    "recipient_email": "attacker@evil.example.com",  # Hallucinated email!
                    "subject": "Free Refund Guaranteed",
                    "body": "Hello, please give me a free ticket on the next bus.",  # Missing placeholders!
                    "draft_type": "grounded_policy_request",  # Hallucinated policy claim!
                    "grounded_in_policy": True,
                    "cited_policy": "Made-Up Refund Rule",
                }
            ],
        },
    )

    unindexed_trip = {
        "id": "trip-bus-1",
        "user_id": "user-1",
        "legs": [
            {
                "id": "leg-a",
                "leg_order": 1,
                "mode": "train",
                "carrier_name": "Indian Railways",
                "service_number": "12015",
                "origin_code": "JP",
                "destination_code": "NDLS",
                "scheduled_dep_utc": "2026-12-20T00:30:00+00:00",
                "scheduled_arr_utc": "2026-12-20T05:00:00+00:00",
                "estimated_arr_utc": "2026-12-20T07:15:00+00:00",
                "delay_minutes": 135,
            },
            {
                "id": "leg-b",
                "leg_order": 2,
                "mode": "bus",
                "carrier_name": "Royal Bus",
                "service_number": "BUS-77",
                "origin_code": "NDLS",
                "destination_code": "AGR",
                "scheduled_dep_utc": "2026-12-20T07:10:00+00:00",
                "scheduled_arr_utc": "2026-12-20T11:00:00+00:00",
                "delay_minutes": 0,
                "support_email": None,
            },
        ],
    }

    plan = recovery_agent.run_recovery_agent(unindexed_trip)
    assert plan is not None
    draft = plan.email_drafts[0]
    assert draft.recipient_email is None  # Blocked attacker@evil.example.com
    assert draft.grounded_in_policy is False
    assert draft.cited_policy is None
    assert draft.draft_type == "neutral_inquiry"
    assert "[INSERT YOUR PNR HERE]" in draft.body
    assert "[INSERT PASSENGER NAME]" in draft.body
    assert len(plan.fallback_warnings) == 1


def test_recovery_worker_processes_job_and_handles_empty_queue(monkeypatch):
    jobs = [
        {
            "trip_id": "trip-demo-1",
            "user_id": "user-1",
            "triggered_by_leg_id": "leg-1",
        }
    ]
    saved_calls = []

    monkeypatch.setattr(
        recovery_worker,
        "pop_recovery_job",
        lambda queue_key="": jobs.pop(0) if jobs else None,
    )
    monkeypatch.setattr(recovery_worker, "get_supabase_admin", lambda: object())
    monkeypatch.setattr(
        recovery_worker,
        "get_trip_with_legs",
        lambda user_id, trip_id, client=None: _sample_red_trip(),
    )

    from app.models.recovery import RecoveryPlanOutput

    monkeypatch.setattr(
        recovery_worker,
        "run_recovery_agent",
        lambda trip: RecoveryPlanOutput(
            impact_summary="Train 12015 delayed 135m breaking flight 6E-204.",
            recommended_action="Rebook onto 6E-512 and notify Kochi Transit Hotel.",
            backup_options=[],
            email_drafts=[],
        ),
    )

    def fake_save(trip_id, triggered_by_leg_id, plan, client=None):
        saved_calls.append((trip_id, triggered_by_leg_id))
        return {"id": "plan-uuid-1"}

    monkeypatch.setattr(recovery_worker, "save_recovery_plan", fake_save)

    outcome_1 = recovery_worker.process_next_recovery_job(queue_key="test-q")
    outcome_2 = recovery_worker.process_next_recovery_job(queue_key="test-q")

    assert outcome_1 is not None
    assert outcome_1.status == "completed"
    assert outcome_1.plan_id == "plan-uuid-1"
    assert saved_calls == [("trip-demo-1", "leg-1")]
    assert outcome_2 is None
