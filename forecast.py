# ============================================================
#  forecast.py — Ambil forecast suhu tertinggi hari ini
#  Guna Open-Meteo API (percuma, tanpa API key)
#
#  Kegunaan:
#  → Tahu bucket mana patut dibeli AWAL PAGI
#  → Sebelum suhu capai tahap tu, pasaran masih murah
# ============================================================

import requests
import logging
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from typing import Optional, Dict
import time

logger = logging.getLogger(__name__)

_cache: Dict[str, tuple] = {}
CACHE_TTL = 1800  # 30 minit — forecast tak berubah kerap


@dataclass
class DayForecast:
    city: str
    date: str
    forecast_high_c: float   # Forecast suhu tertinggi hari ini °C
    forecast_high_f: float   # Same dalam °F
    fetched_at: str


def c_to_f(c: float) -> float:
    return round((c * 9/5) + 32, 1)


def get_forecast(city_display: str, lat: float, lon: float) -> Optional[DayForecast]:
    """
    Ambil forecast suhu tertinggi hari ini dari Open-Meteo.

    Open-Meteo = percuma, tiada API key, accurate.
    Guna data forecast model ECMWF/GFS.
    """
    cache_key = f"{city_display}_{datetime.now(timezone.utc).strftime('%Y%m%d')}"
    if cache_key in _cache:
        data, ts = _cache[cache_key]
        if time.time() - ts < CACHE_TTL:
            return data

    try:
        r = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude":        lat,
                "longitude":       lon,
                "daily":           "temperature_2m_max",
                "timezone":        "auto",
                "forecast_days":   3,
            },
            timeout=10
        )
        r.raise_for_status()
        data = r.json()

        daily = data.get("daily", {})
        dates = daily.get("time", [])
        highs = daily.get("temperature_2m_max", [])

        if not dates or not highs:
            return None

        # Ambil hari ini (index 0)
        today_high = float(highs[0])
        today_date = dates[0]

        result = DayForecast(
            city            = city_display,
            date            = today_date,
            forecast_high_c = round(today_high, 1),
            forecast_high_f = c_to_f(today_high),
            fetched_at      = datetime.now().strftime("%H:%M:%S")
        )
        _cache[cache_key] = (result, time.time())

        logger.info(
            f"  🔮 Forecast {city_display}: "
            f"High = {today_high:.1f}°C / {c_to_f(today_high)}°F"
        )
        return result

    except Exception as e:
        logger.debug(f"Forecast error {city_display}: {e}")
        return None
