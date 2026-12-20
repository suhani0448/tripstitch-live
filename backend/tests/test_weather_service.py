import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

import httpx
from app.services import weather_service
from app.services.weather_service import (
    classify_weather_disruption,
    fetch_hub_weather,
    resolve_hub_coordinates,
)


def test_resolve_hub_coordinates_normalizes_terminals_and_unknown_codes():
    del_t1 = resolve_hub_coordinates("del-t1")
    del_t3 = resolve_hub_coordinates("DEL-T3")
    ndls = resolve_hub_coordinates("NDLS")
    unknown = resolve_hub_coordinates("XYZ-99")

    assert del_t1 is not None and del_t1[0] == "DEL"
    assert del_t3 is not None and del_t3[0] == "DEL"
    assert del_t1 == del_t3
    assert ndls is not None and ndls[0] == "NDLS"
    assert unknown is None


def test_classify_weather_disruption_severity_tiers():
    assert classify_weather_disruption(0, 0.0, 10.0) == ("NONE", 0, "Clear Sky")
    assert classify_weather_disruption(45, 0.0, 5.0) == ("MODERATE", 45, "Dense Fog")
    assert classify_weather_disruption(95, 4.0, 28.0) == ("SEVERE", 90, "Thunderstorm")
    assert classify_weather_disruption(65, 14.2, 20.0) == ("SEVERE", 75, "Heavy Rain")

    wind_risk, wind_delay, wind_label = classify_weather_disruption(2, 0.0, 55.0)
    assert wind_risk == "SEVERE"
    assert wind_delay == 60
    assert "High Winds" in wind_label


def test_fetch_hub_weather_caches_and_reuses_across_same_airport_terminals(monkeypatch):
    mem_cache: dict[str, weather_service.WeatherAssessment] = {}
    http_calls = {"count": 0}

    def fake_get_cache(hub_code: str):
        hit = mem_cache.get(hub_code)
        if hit is None:
            return None
        return weather_service.WeatherAssessment(**{**hit.to_dict(), "cache_hit": True})

    def fake_set_cache(hub_code: str, assessment):
        mem_cache[hub_code] = assessment

    def handler(request: httpx.Request) -> httpx.Response:
        http_calls["count"] += 1
        return httpx.Response(
            200,
            json={
                "current": {
                    "time": "2026-12-20T05:00",
                    "temperature_2m": 11.4,
                    "weather_code": 45,
                    "precipitation": 0.0,
                    "wind_speed_10m": 6.5,
                }
            },
        )

    monkeypatch.setattr(weather_service, "_get_cached_weather", fake_get_cache)
    monkeypatch.setattr(weather_service, "_set_cached_weather", fake_set_cache)

    mock_client = httpx.Client(transport=httpx.MockTransport(handler))
    first = fetch_hub_weather("DEL-T1", use_cache=True, http_client=mock_client)
    second = fetch_hub_weather("DEL-T3", use_cache=True, http_client=mock_client)

    assert http_calls["count"] == 1
    assert first.hub_code == "DEL"
    assert first.cache_hit is False
    assert first.risk_level == "MODERATE"
    assert first.estimated_delay_mins == 45
    assert second.cache_hit is True
    assert second.condition_label == "Dense Fog"


def test_fetch_hub_weather_fails_open_on_network_error_and_unmapped_hub(monkeypatch):
    monkeypatch.setattr(weather_service, "_get_cached_weather", lambda code: None)

    def failing_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("Simulated Open-Meteo timeout")

    failing_client = httpx.Client(transport=httpx.MockTransport(failing_handler))
    timeout_res = fetch_hub_weather("COK", use_cache=True, http_client=failing_client)
    assert timeout_res.risk_level == "NONE"
    assert timeout_res.source == "api_unavailable"

    unmapped_res = fetch_hub_weather("ZZZ", use_cache=False)
    assert unmapped_res.risk_level == "NONE"
    assert unmapped_res.source == "unmapped_hub"
