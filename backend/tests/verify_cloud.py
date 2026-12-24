import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import redis
from supabase import create_client
from app.core.config import get_settings
from app.services.llm_client import _is_usable_key


def verify_all() -> None:
    settings = get_settings()
    print("[1/4] .env loaded via Pydantic Settings.")

    # Verify Supabase tables exist and credentials work
    sb = create_client(settings.supabase_url, settings.supabase_service_role_key)
    for table in ("trips", "trip_legs", "recovery_plans", "policy_chunks"):
        sb.table(table).select("id").limit(1).execute()
    print("[2/4] Supabase connected and all 4 tables verified.")

    # Verify Upstash Redis TLS connection and write/expire cycle
    r = redis.from_url(settings.upstash_redis_url, decode_responses=True)
    assert r.ping() is True, "Redis PING failed"
    r.set("tripstitch:healthcheck", "ok", ex=30)
    assert r.get("tripstitch:healthcheck") == "ok", "Redis GET mismatch"
    print("[3/4] Upstash Redis connected (TLS PING + TTL write verified).")

    # Confirm at least one free LLM key (Groq and/or OpenRouter) is populated
    active_providers = []
    if _is_usable_key(settings.groq_api_key):
        active_providers.append(f"Groq ({settings.groq_model})")
    if _is_usable_key(settings.openrouter_api_key):
        active_providers.append(f"OpenRouter ({settings.openrouter_model})")
    if not active_providers:
        raise ValueError("Set GROQ_API_KEY and/or OPENROUTER_API_KEY in .env.")

    print(f"[4/4] Active LLM provider(s): {', '.join(active_providers)}")
    print("ALL CLOUD SERVICES VERIFIED SUCCESSFULLY.")


if __name__ == "__main__":
    verify_all()