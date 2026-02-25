# ============================================================
#  pws.py — Ambil suhu live dari Wunderground PWS
# ============================================================

import requests
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Dict
from config import WU_API_KEY, WU_API_URL, ICAO_TO_PWS

logger = logging.getLogger(__name__)

_cache: Dict[str, tuple] = {}
CACHE_TTL = 60  # 60 saat — lebih kerap untuk scalping
MIN_VALID_C = -50.0
MAX_VALID_C =  60.0


@dataclass
class StationData:
    icao_code: str
    pws_id: str
    temp_now_c: float
    max_temp_c: float
    temp_now_f: float
    max_temp_f: float
    fetched_at: str


def c_to_f(c: float) -> float:
    return round((c * 9/5) + 32, 1)


def valid(t: float) -> bool:
    return MIN_VALID_C <= t <= MAX_VALID_C


def _today_str() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d")


def fetch_station(icao_code: str, unit: str = "C") -> Optional[StationData]:
    pws_id    = ICAO_TO_PWS.get(icao_code, icao_code)
    cache_key = f"{pws_id}_{_today_str()}"

    if cache_key in _cache:
        data, ts = _cache[cache_key]
        if time.time() - ts < CACHE_TTL:
            return data

    temp_now_c = None
    try:
        r = requests.get(f"{WU_API_URL}/observations/current",
            params={"stationId": pws_id, "format": "json",
                    "units": "m", "apiKey": WU_API_KEY}, timeout=10)
        if r.status_code == 200:
            obs = r.json().get("observations", [])
            if obs:
                raw = float(obs[0].get("metric", {}).get("temp", -999))
                if valid(raw):
                    temp_now_c = raw
    except Exception as e:
        logger.debug(f"Current [{pws_id}]: {e}")

    max_temp_c = None
    try:
        r = requests.get(f"{WU_API_URL}/history/daily",
            params={"stationId": pws_id, "format": "json", "units": "m",
                    "date": _today_str(), "apiKey": WU_API_KEY}, timeout=10)
        if r.status_code == 200:
            obs = r.json().get("observations", [])
            if obs:
                highs = [float(o.get("metric", {}).get("tempHigh", -999)) for o in obs]
                vh = [h for h in highs if valid(h)]
                if vh:
                    max_temp_c = max(vh)
    except Exception as e:
        logger.debug(f"History [{pws_id}]: {e}")

    if temp_now_c is None and max_temp_c is None:
        logger.warning(f"⚠️  Tiada data: {icao_code}→[{pws_id}]")
        return None

    temp_now_c = temp_now_c if temp_now_c is not None else max_temp_c
    max_temp_c = max_temp_c if max_temp_c is not None else temp_now_c

    data = StationData(
        icao_code  = icao_code,
        pws_id     = pws_id,
        temp_now_c = round(temp_now_c, 1),
        max_temp_c = round(max_temp_c, 1),
        temp_now_f = c_to_f(temp_now_c),
        max_temp_f = c_to_f(max_temp_c),
        fetched_at = datetime.now().strftime("%H:%M:%S")
    )
    _cache[cache_key] = (data, time.time())
    return data
