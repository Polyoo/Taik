# ============================================================
#  market_scanner.py — Fetch semua weather events dari Polymarket
# ============================================================

import requests, json, re, logging
from dataclasses import dataclass
from typing import List, Optional
from datetime import datetime, timedelta
from config import GAMMA_API_URL, CITIES, DAYS_AHEAD

logger = logging.getLogger(__name__)


@dataclass
class Bucket:
    temp_label: str
    market_id: str
    token_yes: str
    token_no: str
    price_yes: float
    price_no: float
    bucket_label: str  # alias untuk temp_label


@dataclass
class WeatherEvent:
    city: str
    city_slug: str
    date_str: str
    station_code: str
    wu_unit: str
    buckets: List[Bucket]
    coords_key: str  # Key untuk lookup koordinat


def extract_station(resolution_source: str) -> str:
    if not resolution_source:
        return ""
    url = resolution_source.split("?")[0].rstrip("/")
    return url.split("/")[-1].upper()


def detect_unit(description: str) -> str:
    desc = (description or "").lower()
    return "F" if "fahrenheit" in desc or "°f" in desc else "C"


def parse_temp_label(question: str) -> str:
    m = re.search(r'\bbe\s+(.+?)\s+on\s+', question, re.IGNORECASE)
    return m.group(1).strip() if m else question


def fetch_all_weather_events() -> List[WeatherEvent]:
    logger.info("📡 Scan Polymarket weather events...")
    events = []

    for i in range(DAYS_AHEAD + 1):
        d    = datetime.now() + timedelta(days=i)
        slug_date    = d.strftime("%B-%-d-%Y").lower()
        display_date = d.strftime("%B %-d")

        for city_slug in CITIES:
            slug = f"highest-temperature-in-{city_slug}-on-{slug_date}"
            try:
                r = requests.get(f"{GAMMA_API_URL}/events",
                    params={"slug": slug}, timeout=10)
                r.raise_for_status()
                data = r.json()
                if not data:
                    continue

                markets = data[0].get("markets", [])
                if not markets:
                    continue

                first        = markets[0]
                res_source   = first.get("resolutionSource", "")
                description  = first.get("description", "")
                station_code = extract_station(res_source)
                wu_unit      = detect_unit(description)

                if not station_code:
                    continue

                buckets = []
                for m in markets:
                    try:
                        prices    = json.loads(m.get("outcomePrices", "[]"))
                        outcomes  = json.loads(m.get("outcomes", "[]"))
                        token_ids = json.loads(m.get("clobTokenIds", "[]"))

                        if len(prices) < 2:
                            continue

                        py = float(prices[0])
                        pn = float(prices[1])
                        if py <= 0.001 or py >= 0.999:
                            continue

                        label = parse_temp_label(m.get("question", ""))
                        b = Bucket(
                            temp_label   = label,
                            bucket_label = label,
                            market_id    = m.get("id", ""),
                            token_yes    = token_ids[0] if token_ids else "",
                            token_no     = token_ids[1] if len(token_ids) > 1 else "",
                            price_yes    = py,
                            price_no     = pn
                        )
                        buckets.append(b)
                    except Exception:
                        continue

                if not buckets:
                    continue

                city_display = city_slug.replace("-", " ").title()
                # Coords key — match dengan CITY_COORDS
                coords_key = city_display

                events.append(WeatherEvent(
                    city         = city_display,
                    city_slug    = city_slug,
                    date_str     = display_date,
                    station_code = station_code,
                    wu_unit      = wu_unit,
                    buckets      = buckets,
                    coords_key   = coords_key
                ))
                logger.info(f"  ✅ {city_display} {display_date} | {station_code} | {len(buckets)} buckets")

            except Exception as e:
                logger.debug(f"Skip {city_slug}: {e}")

    logger.info(f"\n📊 {len(events)} events | {sum(len(e.buckets) for e in events)} buckets")
    return events
