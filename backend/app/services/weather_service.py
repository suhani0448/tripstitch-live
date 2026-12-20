from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from typing import Any, Literal
import httpx
from redis.exceptions import RedisError
from app.services.cache import _get_redis_client

RiskLevel = Literal["NONE", "MODERATE", "SEVERE"]

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
WEATHER_CACHE_TTL_SECS = 900  # 15 minutes per hub

# Normalized hub coordinates: code -> (latitude, longitude, display_city)
HUB_COORDINATES: dict[str, tuple[float, float, str]] = {
    "DEL": (28.5562, 77.1000, "New Delhi (IGI Airport)"),
    "NDLS": (28.6429, 77.2191, "New Delhi Railway Station"),
    "NZM": (28.5889, 77.2535, "New Delhi (Hazrat Nizamuddin)"),
    "DLI": (28.6619, 77.2274, "Old Delhi Junction"),
    "JP": (26.9196, 75.7878, "Jaipur Junction"),
    "JAI": (26.8242, 75.8122, "Jaipur Airport"),
    "COK": (10.1520, 76.4019, "Kochi (Cochin Intl)"),
    "ERS": (9.9696, 76.2908, "Kochi (Ernakulam Junction)"),
    "BOM": (19.0896, 72.8656, "Mumbai Airport"),
    "CSMT": (18.9398, 72.8355, "Mumbai CSMT"),
    "MMCT": (18.9690, 72.8194, "Mumbai Central"),
    "BLR": (13.1986, 77.7066, "Bengaluru Airport"),
    "SBC": (12.9781, 77.5697, "Bengaluru City Station"),
    "MAA": (12.9941, 80.1709, "Chennai Airport"),
    "MAS": (13.0827, 80.2750, "Chennai Central"),
    "HYD": (17.2403, 78.4294, "Hyderabad Airport"),
    "SC": (17.4337, 78.5016, "Secunderabad Junction"),
    "CCU": (22.6547, 88.4467, "Kolkata Airport"),
    "HWH": (22.5839, 88.3426, "Howrah Junction"),
    "KOTA": (25.2237, 75.8819, "Kota Junction"),
}

# Standard WMO weather interpretation codes
WMO_LABELS: dict[int, str] = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Dense Fog",
    48: "Depositing Rime Fog",
    51: "Light Drizzle",
    53: "Moderate Drizzle",
    55: "Dense Drizzle",
    56: "Light Freezing Drizzle",
    57: "Dense Freezing Drizzle",
    61: "Slight Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    66: "Light Freezing Rain",
    67: "Heavy Freezing Rain",
    71: "Slight Snow",
    73: "Moderate Snow",
    75: "Heavy Snow",
    77: "Snow Grains",
    80: "Slight Rain Showers",
    81: "Moderate Rain Showers",
    82: "Violent Rain Showers",
    85: "Slight Snow Showers",
    86: "Heavy Snow Showers",
    95: "Thunderstorm",
    96: "Thunderstorm with Slight Hail",
    99: "Thunderstorm with Heavy Hail",
}

SEVERE_WMO_CODES = {65, 67, 75, 82, 86, 95, 96, 99}
FOG_WMO_CODES = {45, 48}
MODERATE_WMO_CODES = {55, 56, 57, 63, 66, 73, 81, 85}


@dataclass(frozen=True)
class WeatherAssessment:
    hub_code: str
    city_name: str
    weather_code: int | None
    condition_label: str
    temperature_c: float | None
    precipitation_mm: float
    wind_speed_kmh: float
    risk_level: RiskLevel
    estimated_delay_mins: int
    source: str
    cache_hit: bool
    observed_at_utc: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def resolve_hub_coordinates(location_code: str) -> tuple[str, float, float, str] | None:
    """Resolve an exact station/airport code or strip terminal suffixes (e.g., DEL-T1 -> DEL)."""
    normalized = location_code.strip().upper()
    if not normalized:
        return None

    if normalized in HUB_COORDINATES:
        lat, lon, city = HUB_COORDINATES[normalized]
        return normalized, lat, lon, city

    base_code = normalized.split("-", 1)[0]
    if base_code in HUB_COORDINATES:
        lat, lon, city = HUB_COORDINATES[base_code]
        return base_code, lat, lon, city

    return None


def classify_weather_disruption(
    weather_code: int,
    precipitation_mm: float,
    wind_speed_kmh: float,
) -> tuple[RiskLevel, int, str]:
    """
    Map live weather telemetry into a deterministic travel disruption tier.
    Returns: (risk_level, estimated_delay_mins, condition_label)
    """
    label = WMO_LABELS.get(weather_code, f"Weather Code {weather_code}")

    if weather_code in {95, 96, 99}:
        return "SEVERE", 90, label
    if weather_code in SEVERE_WMO_CODES or precipitation_mm >= 10.0:
        return "SEVERE", 75, label
    if wind_speed_kmh >= 50.0:
        return "SEVERE", 60, f"{label} (High Winds {wind_speed_kmh:.0f} km/h)"
    if weather_code == 48:
        return "SEVERE", 60, label
    if weather_code == 45:
        return "MODERATE", 45, label
    if weather_code in MODERATE_WMO_CODES or precipitation_mm >= 2.5 or wind_speed_kmh >= 35.0:
        return "MODERATE", 30, label

    return "NONE", 0, label


def _weather_cache_key(hub_code: str) -> str:
    return f"tripstitch:weather:{hub_code.strip().upper()}"


def _get_cached_weather(hub_code: str) -> WeatherAssessment | None:
    try:
        raw = _get_redis_client().get(_weather_cache_key(hub_code))
        if not raw:
            return None
        data = json.loads(raw)
        data["cache_hit"] = True
        return WeatherAssessment(**data)
    except (RedisError, json.JSONDecodeError, TypeError):
        return None


def _set_cached_weather(hub_code: str, assessment: WeatherAssessment) -> None:
    try:
        payload = assessment.to_dict()
        payload["cache_hit"] = False
        _get_redis_client().set(
            _weather_cache_key(hub_code),
            json.dumps(payload),
            ex=WEATHER_CACHE_TTL_SECS,
        )
    except RedisError:
        pass


def delete_cached_weather(hub_code: str) -> None:
    """Remove a cached hub weather entry (useful for tests/reset)."""
    try:
        _get_redis_client().delete(_weather_cache_key(hub_code))
    except RedisError:
        pass


def fetch_hub_weather(
    location_code: str,
    use_cache: bool = True,
    http_client: httpx.Client | None = None,
) -> WeatherAssessment:
    """
    Fetch current travel-relevant weather for a hub via Open-Meteo (with 15-min Redis cache).
    Fails open on unmapped codes or external API errors so watchdog loops never crash.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    resolved = resolve_hub_coordinates(location_code)
    if resolved is None:
        return WeatherAssessment(
            hub_code=location_code.strip().upper() or "UNKNOWN",
            city_name="Unmapped Hub",
            weather_code=None,
            condition_label="Location Not Mapped",
            temperature_c=None,
            precipitation_mm=0.0,
            wind_speed_kmh=0.0,
            risk_level="NONE",
            estimated_delay_mins=0,
            source="unmapped_hub",
            cache_hit=False,
            observed_at_utc=now_iso,
        )

    hub_code, lat, lon, city_name = resolved

    if use_cache:
        cached = _get_cached_weather(hub_code)
        if cached is not None:
            return cached

    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,weather_code,precipitation,wind_speed_10m",
        "timezone": "UTC",
    }

    try:
        if http_client is not None:
            response = http_client.get(OPEN_METEO_FORECAST_URL, params=params)
            response.raise_for_status()
            data = response.json()
        else:
            with httpx.Client(timeout=8.0) as client:
                response = client.get(OPEN_METEO_FORECAST_URL, params=params)
                response.raise_for_status()
                data = response.json()
    except (httpx.HTTPError, ValueError):
        return WeatherAssessment(
            hub_code=hub_code,
            city_name=city_name,
            weather_code=None,
            condition_label="Weather Feed Temporarily Unavailable",
            temperature_c=None,
            precipitation_mm=0.0,
            wind_speed_kmh=0.0,
            risk_level="NONE",
            estimated_delay_mins=0,
            source="api_unavailable",
            cache_hit=False,
            observed_at_utc=now_iso,
        )

    current = data.get("current") or {}
    wmo_code = int(current.get("weather_code", 0))
    temp_c = float(current.get("temperature_2m", 0.0))
    precip_mm = float(current.get("precipitation", 0.0))
    wind_kmh = float(current.get("wind_speed_10m", 0.0))
    observed_at = str(current.get("time") or now_iso)

    risk_level, est_delay, condition_label = classify_weather_disruption(
        weather_code=wmo_code,
        precipitation_mm=precip_mm,
        wind_speed_kmh=wind_kmh,
    )

    assessment = WeatherAssessment(
        hub_code=hub_code,
        city_name=city_name,
        weather_code=wmo_code,
        condition_label=condition_label,
        temperature_c=temp_c,
        precipitation_mm=precip_mm,
        wind_speed_kmh=wind_kmh,
        risk_level=risk_level,
        estimated_delay_mins=est_delay,
        source="open-meteo",
        cache_hit=False,
        observed_at_utc=observed_at,
    )

    if use_cache:
        _set_cached_weather(hub_code, assessment)

    return assessment
