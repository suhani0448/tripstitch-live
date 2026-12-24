import json
from pathlib import Path
import sys
from typing import Any, TypedDict

ROOT_DIR = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from langgraph.graph import END, START, StateGraph
from app.models.recovery import (
    BackupOption,
    DraftTone,
    EmailDraft,
    PolicyCitation,
    RecoveryPlanOutput,
)
from app.services.backup_routes import find_catchable_backups
from app.services.buffer_engine import evaluate_trip_buffers
from app.services.llm_client import generate_structured_json
from app.services.policy_search import search_carrier_policies

VALID_DRAFT_TONES: set[str] = {
    "grounded_policy_request",
    "neutral_inquiry",
    "late_checkin_notice",
}

RECOVERY_SYSTEM_PROMPT = """You are TripStitch Live's travel recovery assistant.
Your job is to produce a clear, calm recovery plan and ready-to-send support email drafts
using ONLY the verified facts, catchable backup options, and carrier policy excerpts provided.

NON-NEGOTIABLE SAFETY RULES:
1. NEVER invent PNRs, booking references, ticket numbers, phone numbers, or passenger names.
   Always write [INSERT YOUR PNR HERE] and [INSERT PASSENGER NAME] inside every email body.
2. NEVER invent carrier policies, free rebooking guarantees, or refund rights.
   If a carrier has grounded_policy=false, set draft_type="neutral_inquiry",
   grounded_in_policy=false, cited_policy=null, and politely ask what options are available.
3. ONLY recommend backup options from the provided catchable_backups list.
4. If missed_leg.mode is "hotel", draft a clear late check-in room-hold email for the hotel front
   desk (draft_type="late_checkin_notice") citing the updated arrival time and requesting they hold
   the room past cutoff. Otherwise, draft one email for the missed carrier leg, plus a short late
   check-in notice email if a downstream hotel is impacted.

RETURN STRICT JSON ONLY WITH THIS SHAPE:
{
  "impact_summary": "1-2 clear sentences explaining the delay, broken connection, or late hotel check-in risk.",
  "recommended_action": "1-2 clear sentences telling the traveler which option to take and who to notify first.",
  "email_drafts": [
    {
      "target_leg_service": "exact service_number of the leg being emailed about",
      "recipient_name": "carrier or hotel support team name",
      "recipient_email": "support email from input or null",
      "subject": "clear, urgent subject line including service number",
      "body": "polite, ready-to-send email body containing [INSERT YOUR PNR HERE] and [INSERT PASSENGER NAME]",
      "draft_type": "grounded_policy_request" | "neutral_inquiry" | "late_checkin_notice",
      "grounded_in_policy": true | false,
      "cited_policy": "Operator (policy_category) or null"
    }
  ]
}
"""


class RecoveryState(TypedDict, total=False):
    trip_id: str
    user_id: str
    legs: list[dict[str, Any]]
    evaluation: dict[str, Any]
    needs_recovery: bool
    trigger_leg: dict[str, Any] | None
    missed_leg: dict[str, Any] | None
    downstream_legs: list[dict[str, Any]]
    backup_options: list[dict[str, Any]]
    policy_citations: list[dict[str, Any]]
    grounded_by_service: dict[str, str | None]
    fallback_warnings: list[str]
    raw_llm_plan: dict[str, Any]
    final_plan: dict[str, Any] | None


def analyze_disruption(state: RecoveryState) -> dict[str, Any]:
    """Node 1: Identify the upstream trigger leg, directly impacted next leg, and downstream legs."""
    legs = sorted(
        state.get("legs") or [],
        key=lambda item: int(item.get("leg_order") or 0),
    )
    evaluation = state.get("evaluation") or evaluate_trip_buffers(legs).to_dict()

    if evaluation.get("overall_status") != "RED" or len(legs) < 2:
        return {
            "legs": legs,
            "evaluation": evaluation,
            "needs_recovery": False,
            "trigger_leg": None,
            "missed_leg": None,
            "downstream_legs": [],
            "final_plan": None,
        }

    # Find the exact leg pair where the first RED broken connection / cutoff risk occurred
    trigger_idx = 0
    trigger_order = evaluation.get("triggered_by_leg_order")
    if isinstance(trigger_order, int) and 1 <= trigger_order < len(legs):
        trigger_idx = trigger_order - 1
    else:
        for conn in evaluation.get("connections") or []:
            if conn.get("status") == "RED":
                idx = int(conn["from_leg_order"]) - 1
                if 0 <= idx < len(legs) - 1:
                    trigger_idx = idx
                    break

    trigger_leg = legs[trigger_idx]
    missed_leg = legs[trigger_idx + 1]
    downstream_legs = legs[trigger_idx + 2 :]

    return {
        "legs": legs,
        "evaluation": evaluation,
        "needs_recovery": True,
        "trigger_leg": trigger_leg,
        "missed_leg": missed_leg,
        "downstream_legs": downstream_legs,
    }


def _route_after_analysis(state: RecoveryState) -> str:
    return "gather_policies_and_backups" if state.get("needs_recovery") else END


def gather_policies_and_backups(state: RecoveryState) -> dict[str, Any]:
    """Node 2: Run deterministic backup route / hotel-hold math + grounded pgvector policy searches."""
    trigger_leg = state["trigger_leg"]
    missed_leg = state["missed_leg"]
    downstream_legs = state.get("downstream_legs") or []
    assert trigger_leg is not None and missed_leg is not None

    backups = find_catchable_backups(
        delayed_prev_leg=trigger_leg,
        missed_leg=missed_leg,
        downstream_legs=downstream_legs,
        max_options=3,
    )

    citations: list[dict[str, Any]] = []
    grounded_by_service: dict[str, str | None] = {}
    fallback_warnings: list[str] = []

    missed_mode = str(missed_leg.get("mode", "")).strip().lower()
    if missed_mode == "hotel":
        missed_context = (
            f"{missed_leg.get('fare_tier') or 'Prepaid'} late check-in after cutoff due to "
            f"rebooked or delayed incoming {trigger_leg['mode']} {trigger_leg['service_number']}"
        )
    else:
        missed_context = (
            f"{missed_leg.get('fare_tier') or 'Standard'} missed {missed_leg['mode']} connection "
            f"due to incoming {trigger_leg['mode']} delayed by {trigger_leg.get('delay_minutes', 0)} minutes"
        )

    missed_policy = search_carrier_policies(
        operator_name=missed_leg["carrier_name"],
        mode=missed_leg["mode"],
        disruption_context=missed_context,
    )
    if missed_policy.grounded:
        top = missed_policy.citations[0]
        grounded_by_service[missed_leg["service_number"]] = (
            f"{top.operator_name} ({top.policy_category})"
        )
        citations.extend(c.model_dump() for c in missed_policy.citations)
    else:
        grounded_by_service[missed_leg["service_number"]] = None
        if missed_policy.fallback_notice:
            fallback_warnings.append(missed_policy.fallback_notice)

    for d_leg in downstream_legs:
        if str(d_leg.get("mode", "")).lower() != "hotel":
            continue
        hotel_policy = search_carrier_policies(
            operator_name=d_leg["carrier_name"],
            mode="hotel",
            disruption_context=(
                f"{d_leg.get('fare_tier') or 'Prepaid'} late check-in after cutoff due to rebooked travel"
            ),
        )
        if hotel_policy.grounded:
            top_h = hotel_policy.citations[0]
            grounded_by_service[d_leg["service_number"]] = (
                f"{top_h.operator_name} ({top_h.policy_category})"
            )
            citations.extend(c.model_dump() for c in hotel_policy.citations)
        else:
            grounded_by_service[d_leg["service_number"]] = None
            if hotel_policy.fallback_notice:
                fallback_warnings.append(hotel_policy.fallback_notice)

    return {
        "backup_options": [opt.model_dump() for opt in backups],
        "policy_citations": citations,
        "grounded_by_service": grounded_by_service,
        "fallback_warnings": fallback_warnings,
    }


def _strip_leg_for_llm(leg: dict[str, Any]) -> dict[str, Any]:
    """Pass only zero-PII schedule fields to the LLM."""
    return {
        "mode": leg.get("mode"),
        "carrier_name": leg.get("carrier_name"),
        "service_number": leg.get("service_number"),
        "origin_code": leg.get("origin_code"),
        "destination_code": leg.get("destination_code"),
        "scheduled_dep_utc": leg.get("scheduled_dep_utc"),
        "scheduled_arr_utc": leg.get("scheduled_arr_utc"),
        "estimated_arr_utc": leg.get("estimated_arr_utc"),
        "delay_minutes": leg.get("delay_minutes", 0),
        "fare_tier": leg.get("fare_tier"),
        "support_email": leg.get("support_email"),
    }


def draft_recovery_plan(state: RecoveryState) -> dict[str, Any]:
    """Node 3: Call LLM in deterministic JSON mode to write action steps and email drafts."""
    trigger_leg = state["trigger_leg"]
    missed_leg = state["missed_leg"]
    downstream_legs = state.get("downstream_legs") or []
    assert trigger_leg is not None and missed_leg is not None

    prompt_context = {
        "evaluation_summary": state["evaluation"].get("impact_summary"),
        "trigger_leg": _strip_leg_for_llm(trigger_leg),
        "missed_leg": _strip_leg_for_llm(missed_leg),
        "downstream_legs": [_strip_leg_for_llm(leg) for leg in downstream_legs],
        "catchable_backups": state.get("backup_options") or [],
        "verified_policy_citations": state.get("policy_citations") or [],
        "grounded_policy_by_service": state.get("grounded_by_service") or {},
        "fallback_warnings": state.get("fallback_warnings") or [],
    }

    user_prompt = (
        "Generate the recovery plan and support email drafts strictly from these verified facts:\n"
        f"{json.dumps(prompt_context, indent=2)}"
    )
    raw_plan = generate_structured_json(RECOVERY_SYSTEM_PROMPT, user_prompt)
    return {"raw_llm_plan": raw_plan}


def _ensure_placeholders(body: str) -> str:
    text = body.strip()
    missing_lines = []
    if "[INSERT YOUR PNR HERE]" not in text:
        missing_lines.append("Booking Reference (PNR): [INSERT YOUR PNR HERE]")
    if "[INSERT PASSENGER NAME]" not in text:
        missing_lines.append("Passenger Name: [INSERT PASSENGER NAME]")
    if missing_lines:
        text = text + "\n\n" + "\n".join(missing_lines)
    return text


def verify_and_finalize(state: RecoveryState) -> dict[str, Any]:
    """
    Node 4: Deterministic guardrail pass.
    Enforces verified support emails, PNR placeholders, true RAG grounding flags,
    and unmodified Python backup options before validating via Pydantic.
    """
    raw = state.get("raw_llm_plan") or {}
    legs = state.get("legs") or []
    missed_leg = state["missed_leg"]
    grounded_by_service = state.get("grounded_by_service") or {}
    assert missed_leg is not None

    leg_by_service = {str(leg["service_number"]).upper(): leg for leg in legs}

    verified_drafts: list[EmailDraft] = []
    for raw_draft in raw.get("email_drafts") or []:
        if not isinstance(raw_draft, dict):
            continue

        svc = str(raw_draft.get("target_leg_service") or missed_leg["service_number"]).strip().upper()
        matched_leg = leg_by_service.get(svc, missed_leg)
        canonical_svc = matched_leg["service_number"]
        leg_mode = str(matched_leg.get("mode", "")).lower()

        verified_citation = grounded_by_service.get(canonical_svc)
        is_grounded = verified_citation is not None

        raw_tone = str(raw_draft.get("draft_type") or "").strip().lower()
        if not is_grounded:
            draft_type: DraftTone = "neutral_inquiry"
        elif leg_mode == "hotel" or raw_tone == "late_checkin_notice":
            draft_type = "late_checkin_notice"
        elif raw_tone in VALID_DRAFT_TONES:
            draft_type = raw_tone  # type: ignore[assignment]
        else:
            draft_type = "grounded_policy_request"

        body = _ensure_placeholders(str(raw_draft.get("body") or ""))
        if len(body) < 20:
            body = (
                f"Hello {matched_leg['carrier_name']} Support Team,\n\n"
                f"My journey involving {canonical_svc} has been disrupted by an upstream delay. "
                "Could you please advise on available rebooking or hold options?\n\n"
                "Booking Reference (PNR): [INSERT YOUR PNR HERE]\n"
                "Passenger Name: [INSERT PASSENGER NAME]"
            )

        subject = str(raw_draft.get("subject") or f"Urgent Assistance Needed: {canonical_svc}").strip()
        if len(subject) < 5:
            subject = f"Urgent Assistance Needed: {canonical_svc}"

        verified_drafts.append(
            EmailDraft(
                target_leg_service=canonical_svc,
                recipient_name=str(
                    raw_draft.get("recipient_name") or f"{matched_leg['carrier_name']} Support"
                )[:100],
                recipient_email=matched_leg.get("support_email"),
                subject=subject[:180],
                body=body[:3000],
                draft_type=draft_type,
                grounded_in_policy=is_grounded,
                cited_policy=verified_citation if is_grounded else None,
            )
        )

    # Guarantee at least one safe draft if LLM returned an empty list
    if not verified_drafts:
        canonical_svc = missed_leg["service_number"]
        leg_mode = str(missed_leg.get("mode", "")).lower()
        verified_citation = grounded_by_service.get(canonical_svc)
        is_grounded = verified_citation is not None
        if leg_mode == "hotel":
            fallback_subject = f"Late Check-In Room Hold Request: {canonical_svc}"
            fallback_body = (
                f"Hello {missed_leg['carrier_name']} Front Desk,\n\n"
                f"Due to a delayed connecting journey, I will arrive past the standard check-in cutoff "
                f"for booking {canonical_svc}. Please hold my reservation for late arrival and confirm.\n\n"
                "Booking Reference (PNR): [INSERT YOUR PNR HERE]\n"
                "Passenger Name: [INSERT PASSENGER NAME]"
            )
            fallback_tone: DraftTone = "late_checkin_notice" if is_grounded else "neutral_inquiry"
        else:
            fallback_subject = f"Urgent Assistance Needed: {canonical_svc}"
            fallback_body = (
                f"Hello {missed_leg['carrier_name']} Support Team,\n\n"
                f"My journey involving {canonical_svc} has been disrupted by an upstream delay. "
                "Could you please advise on available rebooking options?\n\n"
                "Booking Reference (PNR): [INSERT YOUR PNR HERE]\n"
                "Passenger Name: [INSERT PASSENGER NAME]"
            )
            fallback_tone = "grounded_policy_request" if is_grounded else "neutral_inquiry"

        verified_drafts.append(
            EmailDraft(
                target_leg_service=canonical_svc,
                recipient_name=f"{missed_leg['carrier_name']} Support",
                recipient_email=missed_leg.get("support_email"),
                subject=fallback_subject,
                body=fallback_body,
                draft_type=fallback_tone,
                grounded_in_policy=is_grounded,
                cited_policy=verified_citation if is_grounded else None,
            )
        )

    impact_summary = str(
        raw.get("impact_summary") or state["evaluation"].get("impact_summary") or "Connection disrupted."
    ).strip()
    if len(impact_summary) < 10:
        impact_summary = "Travel disruption detected affecting downstream itinerary connections."

    recommended_action = str(
        raw.get("recommended_action")
        or "Review the recovery option below and send the drafted notice before cutoff."
    ).strip()
    if len(recommended_action) < 10:
        recommended_action = "Contact support immediately using the drafted notice below."

    validated = RecoveryPlanOutput(
        impact_summary=impact_summary[:800],
        recommended_action=recommended_action[:500],
        backup_options=[BackupOption.model_validate(opt) for opt in (state.get("backup_options") or [])],
        email_drafts=verified_drafts,
        policy_citations=[PolicyCitation.model_validate(c) for c in (state.get("policy_citations") or [])],
        fallback_warnings=list(state.get("fallback_warnings") or []),
    )

    return {"final_plan": validated.model_dump()}


def build_recovery_graph():
    """Compile the 4-node LangGraph recovery workflow."""
    graph = StateGraph(RecoveryState)
    graph.add_node("analyze_disruption", analyze_disruption)
    graph.add_node("gather_policies_and_backups", gather_policies_and_backups)
    graph.add_node("draft_recovery_plan", draft_recovery_plan)
    graph.add_node("verify_and_finalize", verify_and_finalize)

    graph.add_edge(START, "analyze_disruption")
    graph.add_conditional_edges(
        "analyze_disruption",
        _route_after_analysis,
        {
            "gather_policies_and_backups": "gather_policies_and_backups",
            END: END,
        },
    )
    graph.add_edge("gather_policies_and_backups", "draft_recovery_plan")
    graph.add_edge("draft_recovery_plan", "verify_and_finalize")
    graph.add_edge("verify_and_finalize", END)

    return graph.compile()


RECOVERY_GRAPH = build_recovery_graph()


def run_recovery_agent(trip_data: dict[str, Any]) -> RecoveryPlanOutput | None:
    """
    Execute the compiled LangGraph recovery agent on a trip dict (from get_trip_with_legs).
    Returns a validated RecoveryPlanOutput, or None if the trip is not currently RED.
    """
    initial_state: RecoveryState = {
        "trip_id": str(trip_data.get("id", "")),
        "user_id": str(trip_data.get("user_id", "")),
        "legs": list(trip_data.get("legs") or []),
    }
    if trip_data.get("evaluation"):
        initial_state["evaluation"] = trip_data["evaluation"]

    result = RECOVERY_GRAPH.invoke(initial_state)
    final_plan = result.get("final_plan")
    if not final_plan:
        return None
    return RecoveryPlanOutput.model_validate(final_plan)