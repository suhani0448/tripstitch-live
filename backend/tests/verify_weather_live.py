import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.services.weather_service import delete_cached_weather, fetch_hub_weather


def verify_weather_live() -> None:
    hubs_to_clean = ["DEL", "JP", "COK"]
    for code in hubs_to_clean:
        delete_cached_weather(code)

    try:
        # 1. Cold calls to live Open-Meteo API
        del_t1 = fetch_hub_weather("DEL-T1", use_cache=True)
        assert del_t1.source == "open-meteo", f"Expected live open-meteo, got {del_t1.source}"
        assert del_t1.cache_hit is False
        print(
            f"[1/4] DEL-T1 -> {del_t1.hub_code} ({del_t1.city_name}): "
            f"{del_t1.condition_label}, {del_t1.temperature_c}C, wind={del_t1.wind_speed_kmh} km/h | "
            f"risk={del_t1.risk_level} (+{del_t1.estimated_delay_mins}m) | cache_hit={del_t1.cache_hit}"
        )

        # 2. Terminal sharing proof: DEL-T3 must hit DEL's 15-min Upstash Redis cache
        del_t3 = fetch_hub_weather("DEL-T3", use_cache=True)
        assert del_t3.cache_hit is True, "Expected DEL-T3 to reuse DEL Redis weather cache!"
        assert del_t3.hub_code == "DEL"
        print(f"[2/4] DEL-T3 reused DEL 15-min Redis cache cleanly (cache_hit={del_t3.cache_hit}).")

        # 3. Verify Jaipur and Kochi live feeds
        jp = fetch_hub_weather("JP", use_cache=True)
        cok = fetch_hub_weather("COK", use_cache=True)
        assert jp.source == "open-meteo" and cok.source == "open-meteo"
        print(f"[3/4] JP ({jp.city_name}): {jp.condition_label}, {jp.temperature_c}C | risk={jp.risk_level}")
        print(f"[4/4] COK ({cok.city_name}): {cok.condition_label}, {cok.temperature_c}C | risk={cok.risk_level}")
        print("LIVE HUB WEATHER MONITOR VERIFIED SUCCESSFULLY.")
    finally:
        for code in hubs_to_clean:
            delete_cached_weather(code)
        print("Cleanup complete: temporary weather cache keys removed.")


if __name__ == "__main__":
    verify_weather_live()
