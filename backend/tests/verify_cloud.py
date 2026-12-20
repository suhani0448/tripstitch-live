import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import redis
from supabase import create_client
from app.core.config import get_settings


def verify_all() -> None:
    settings = get_settings()
    print("[1/3] .env loaded via Pydantic Settings.")

    # Verify Supabase tables exist and credentials work
    sb = create_client(settings.supabase_url, settings.supabase_service_role_key)
    for table in ("trips", "trip_legs", "recovery_plans", "policy_chunks"):
        sb.table(table).select("id").limit(1).execute()
    print("[2/3] Supabase connected and all 4 tables verified.")

    # Verify Upstash Redis TLS connection and write/expire cycle
    r = redis.from_url(settings.upstash_redis_url, decode_responses=True)
    assert r.ping() is True, "Redis PING failed"
    r.set("tripstitch:healthcheck", "ok", ex=30)
    assert r.get("tripstitch:healthcheck") == "ok", "Redis GET mismatch"
    print("[3/3] Upstash Redis connected (TLS PING + TTL write verified).")

    # Confirm Gemini key is populated
    if "your-gemini-api-key" in settings.gemini_api_key or not settings.gemini_api_key.strip():
        raise ValueError("GEMINI_API_KEY is still a placeholder in .env")
    print("ALL CLOUD SERVICES VERIFIED SUCCESSFULLY.")


if __name__ == "__main__":
    verify_all()
