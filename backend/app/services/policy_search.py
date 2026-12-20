from dataclasses import dataclass
from typing import Any
from supabase import Client
from app.models.recovery import PolicyCitation
from app.services.embeddings import embed_query
from app.services.trip_repository import get_supabase_admin

DEFAULT_POLICY_THRESHOLD = 0.65
DEFAULT_POLICY_MATCH_COUNT = 2


@dataclass(frozen=True)
class PolicySearchResult:
    query: str
    operator_name: str
    mode: str
    grounded: bool
    citations: list[PolicyCitation]
    fallback_notice: str | None = None


def search_carrier_policies(
    operator_name: str,
    mode: str,
    disruption_context: str,
    match_threshold: float = DEFAULT_POLICY_THRESHOLD,
    match_count: int = DEFAULT_POLICY_MATCH_COUNT,
    client: Client | None = None,
) -> PolicySearchResult:
    """
    Search Supabase pgvector for verified carrier/hotel disruption policies.
    Returns grounded=False with an explicit fallback notice when no chunk clears
    the similarity threshold (prevents LLM policy hallucination).
    """
    sb = client or get_supabase_admin()
    clean_mode = mode.strip().lower()
    query_text = f"{operator_name.strip()} {clean_mode} policy: {disruption_context.strip()}"

    query_vec = embed_query(query_text)
    response = sb.rpc(
        "match_policy_chunks",
        {
            "query_embedding": query_vec,
            "match_threshold": match_threshold,
            "match_count": match_count,
            "filter_mode": clean_mode,
        },
    ).execute()

    rows: list[dict[str, Any]] = response.data or []
    citations = [
        PolicyCitation(
            operator_name=row["operator_name"],
            mode=row["mode"],
            policy_category=row["policy_category"],
            similarity=round(float(row["similarity"]), 4),
            excerpt=row["content"][:600],
        )
        for row in rows
    ]

    if not citations:
        return PolicySearchResult(
            query=query_text,
            operator_name=operator_name,
            mode=clean_mode,
            grounded=False,
            citations=[],
            fallback_notice=(
                f"No verified policy found in knowledge base for {operator_name} ({clean_mode}). "
                "Use a neutral inquiry without claiming fee waivers or refunds."
            ),
        )

    return PolicySearchResult(
        query=query_text,
        operator_name=operator_name,
        mode=clean_mode,
        grounded=True,
        citations=citations,
        fallback_notice=None,
    )
