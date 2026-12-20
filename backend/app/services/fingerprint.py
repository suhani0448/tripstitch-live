from datetime import datetime, timezone
import hashlib
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def local_to_utc_iso(local_iso: str, tz_name: str = "Asia/Kolkata") -> str:
    """Convert a local 'YYYY-MM-DDTHH:MM' string into an ISO-8601 UTC string."""
    naive = datetime.fromisoformat(local_iso)
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError:
        tz = ZoneInfo("Asia/Kolkata")

    aware_local = naive.replace(tzinfo=tz)
    aware_utc = aware_local.astimezone(timezone.utc)
    return aware_utc.isoformat()


def compute_leg_fingerprint(
    user_id: str,
    trip_id: str,
    mode: str,
    service_number: str,
    origin_code: str,
    departure_local: str,
) -> str:
    """
    Generate a deterministic, zero-PNR SHA-256 fingerprint for idempotent UPSERT.
    Uses departure date (YYYY-MM-DD) so schedule time revisions update the same leg.
    """
    dep_date = departure_local[:10].strip()
    canonical = "|".join(
        [
            user_id.strip().lower(),
            trip_id.strip().lower(),
            mode.strip().lower(),
            service_number.strip().upper(),
            origin_code.strip().upper(),
            dep_date,
        ]
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
