import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from supabase import create_client
from app.core.config import get_settings
from app.services.embeddings import embed_query


def search_policies(sb, query: str, filter_mode: str | None, threshold: float = 0.65) -> list[dict]:
    q_vec = embed_query(query)
    res = sb.rpc(
        "match_policy_chunks",
        {
            "query_embedding": q_vec,
            "match_threshold": threshold,
            "match_count": 2,
            "filter_mode": filter_mode,
        },
    ).execute()
    return res.data or []


def verify_rag() -> None:
    settings = get_settings()
    sb = create_client(settings.supabase_url, settings.supabase_service_role_key)

    # Test 1: Flight disruption rule
    flight_hits = search_policies(
        sb,
        "IndiGo Saver Fare missed flight connection because of morning fog train delay",
        filter_mode="flight",
    )
    assert len(flight_hits) >= 1, "Expected at least 1 IndiGo policy match"
    assert flight_hits[0]["operator_name"] == "IndiGo", f"Unexpected top match: {flight_hits[0]['operator_name']}"
    print(f"[1/3] Flight RAG Match: {flight_hits[0]['operator_name']} ({flight_hits[0]['policy_category']}) | similarity={flight_hits[0]['similarity']:.4f}")

    # Test 2: Hotel late check-in rule
    hotel_hits = search_policies(
        sb,
        "Kochi Transit Hotel arriving late at 9:45 PM after 8 PM cutoff hold prepaid room",
        filter_mode="hotel",
    )
    assert len(hotel_hits) >= 1, "Expected at least 1 Hotel policy match"
    assert hotel_hits[0]["operator_name"] == "Kochi Transit Hotel", f"Unexpected top match: {hotel_hits[0]['operator_name']}"
    print(f"[2/3] Hotel RAG Match:  {hotel_hits[0]['operator_name']} ({hotel_hits[0]['policy_category']}) | similarity={hotel_hits[0]['similarity']:.4f}")

    # Test 3: Anti-hallucination fallback (unindexed regional bus)
    bus_hits = search_policies(
        sb,
        "Royal Rajasthan Private Sleeper Bus cancellation refund policy for traffic delay",
        filter_mode="bus",
    )
    assert len(bus_hits) == 0, f"Expected 0 matches for unindexed bus operator, got {len(bus_hits)}"
    print("[3/3] Hallucination Guard Verified: 0 matches returned for unindexed bus operator -> triggers Neutral Inquiry fallback.")

    print("RAG POLICY KNOWLEDGE BASE VERIFIED SUCCESSFULLY.")


if __name__ == "__main__":
    verify_rag()
