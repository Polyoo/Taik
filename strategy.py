# ============================================================
#  strategy.py — Logic masuk/keluar position
#
#  STRATEGI LENGKAP:
#  1. Pagi: Tengok forecast → beli bucket yang dijangka menang
#  2. Tengahari: Suhu naik → jual bila pasaran delay naik harga
#  3. Kalau suhu terus naik ke bucket seterusnya → beli lagi
#  4. Kalau suhu turun → hold sampai resolve
# ============================================================

import re
import logging
from dataclasses import dataclass
from typing import Optional, List, Tuple
from config import (
    MIN_EDGE_ENTRY, MIN_CONFIDENCE_ENTRY,
    KELLY_FRACTION, MIN_BET, MAX_BET, BANKROLL,
    NEXT_BUCKET_TEMP_TRIGGER, MAX_EXPOSURE
)

logger = logging.getLogger(__name__)


@dataclass
class EntrySignal:
    action: str          # "BUY"
    bucket_label: str
    bucket_val: float
    bucket_unit: str
    token_id: str
    market_id: str
    entry_price: float
    true_prob: float
    edge: float
    ev: float
    bet_size: float
    shares: float
    reason: str


def parse_bucket(label: str) -> Tuple[Optional[float], str, str]:
    """
    Parse bucket label → (nilai, jenis, unit)
    """
    label_lower = label.lower()
    unit = "F" if re.search(r'\d+\s*°?\s*f\b', label_lower) else "C"

    # Between range
    m = re.search(r'between\s+(-?\d+(?:\.\d+)?)\s*[-–]\s*(-?\d+(?:\.\d+)?)', label_lower)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        return ((lo + hi) / 2, "exact", unit)

    m = re.search(r'(-?\d+(?:\.\d+)?)', label)
    if not m:
        return (None, "exact", unit)

    val = float(m.group(1))
    if any(w in label_lower for w in ["below", "under", "or less"]):
        return (val, "below", unit)
    elif any(w in label_lower for w in ["higher", "above", "over", "or more"]):
        return (val, "above", unit)
    return (val, "exact", unit)


def forecast_probability(
    forecast_high: float,
    bucket_val: float,
    bucket_type: str
) -> float:
    """
    Kira kebarangkalian berdasarkan FORECAST (bukan suhu sekarang).
    Digunakan untuk entry awal pagi.

    forecast_high = jangkaan suhu tertinggi hari ini
    """
    diff = forecast_high - bucket_val

    if bucket_type == "exact":
        if abs(diff) < 0.5:    return 0.82   # Forecast tepat pada bucket
        elif abs(diff) < 1.5:  return 0.55   # Dekat
        elif abs(diff) < 2.5:  return 0.25   # Agak jauh
        else:                  return 0.05   # Jauh

    elif bucket_type == "above":
        if diff >= 2:    return 0.88
        elif diff >= 1:  return 0.75
        elif diff >= 0:  return 0.55
        elif diff >= -1: return 0.25
        else:            return 0.05

    elif bucket_type == "below":
        if diff <= -2:   return 0.88
        elif diff <= -1: return 0.75
        elif diff <= 0:  return 0.55
        elif diff <= 1:  return 0.25
        else:            return 0.05

    return 0.5


def live_probability(
    max_temp: float,
    bucket_val: float,
    bucket_type: str
) -> float:
    """
    Kira kebarangkalian berdasarkan MAX TEMP SEBENAR (live PWS).
    Digunakan bila suhu dah hampir atau capai bucket.
    Lebih confident dari forecast.
    """
    max_int = round(max_temp)

    if bucket_type == "exact":
        if max_int == round(bucket_val):  return 0.90
        elif abs(max_int - bucket_val) <= 1: return 0.07
        else:                             return 0.02

    elif bucket_type == "below":
        if max_temp <= bucket_val:        return 0.90
        elif max_temp <= bucket_val + 1:  return 0.08
        else:                             return 0.02

    elif bucket_type == "above":
        if max_temp >= bucket_val:        return 0.90
        elif max_temp >= bucket_val - 1:  return 0.08
        else:                             return 0.02

    return 0.5


def calculate_entry(
    prob: float,
    yes_price: float,
    bankroll: float
) -> Tuple[float, float, float, float]:
    """
    Kira EV, Kelly, bet size, shares.
    Return: (ev, kelly_frac, bet_size, shares)
    """
    if yes_price <= 0 or yes_price >= 1:
        return 0, 0, 0, 0

    ev = (prob * (1 - yes_price)) - ((1 - prob) * yes_price)
    if ev <= 0:
        return ev, 0, 0, 0

    b  = (1 - yes_price) / yes_price
    kf = max(0, (prob * b - (1 - prob)) / b)
    ks = kf * KELLY_FRACTION
    bet = max(MIN_BET, min(MAX_BET, bankroll * ks))
    shares = round(bet / yes_price, 2)

    return ev, round(ks, 4), round(bet, 2), shares


def find_entry_signals(
    buckets,
    station_data,
    forecast,
    existing_positions: list,
    total_exposure: float
) -> List[EntrySignal]:
    """
    Cari peluang masuk position baru.

    Dua jenis entry:
    1. FORECAST ENTRY — Pagi awal, berdasarkan forecast
    2. LIVE ENTRY — Suhu live dah dekat/capai bucket seterusnya
    """
    signals = []
    existing_labels = {p.bucket_label for p in existing_positions}

    for bucket in buckets:
        # Skip kalau dah ada position untuk bucket ini
        if bucket.bucket_label in existing_labels:
            continue

        yes_price = bucket.price_yes
        if yes_price <= 0.001 or yes_price >= 0.999:
            continue

        val, btype, unit = parse_bucket(bucket.temp_label)
        if val is None:
            continue

        # Pilih suhu yang betul
        max_temp = station_data.max_temp_f if unit == "F" else station_data.max_temp_c

        # ── Kira probability ─────────────────────────
        # Guna live prob kalau suhu dah dekat, forecast prob kalau masih jauh
        if abs(max_temp - val) <= 2:
            # Suhu dah dekat — guna live data (lebih tepat)
            prob = live_probability(max_temp, val, btype)
            entry_type = "LIVE"
        elif forecast:
            # Guna forecast
            fc_temp = forecast.forecast_high_f if unit == "F" else forecast.forecast_high_c
            prob = forecast_probability(fc_temp, val, btype)
            entry_type = "FORECAST"
        else:
            continue

        # Semak edge
        edge = prob - yes_price
        if prob < MIN_CONFIDENCE_ENTRY or edge < MIN_EDGE_ENTRY:
            continue

        # Semak exposure
        ev, kelly_frac, bet_size, shares = calculate_entry(prob, yes_price, BANKROLL)
        if ev <= 0 or bet_size <= 0:
            continue

        if total_exposure + bet_size > MAX_EXPOSURE:
            logger.warning(f"  ⚠️  Had exposure ${MAX_EXPOSURE} dicapai")
            continue

        reason = (
            f"[{entry_type}] "
            f"{'Forecast' if entry_type == 'FORECAST' else 'Live MAX'}="
            f"{(forecast.forecast_high_c if unit=='C' else forecast.forecast_high_f) if entry_type=='FORECAST' else max_temp:.1f}°{unit} "
            f"→ '{bucket.temp_label}' | "
            f"Kita={prob*100:.0f}% Pasaran={yes_price*100:.0f}% Edge={edge*100:.1f}%"
        )

        signals.append(EntrySignal(
            action       = "BUY",
            bucket_label = bucket.temp_label,
            bucket_val   = val,
            bucket_unit  = unit,
            token_id     = bucket.token_yes,
            market_id    = bucket.market_id,
            entry_price  = yes_price,
            true_prob    = prob,
            edge         = edge,
            ev           = ev,
            bet_size     = bet_size,
            shares       = shares,
            reason       = reason
        ))

    # Susun ikut edge terbesar
    signals.sort(key=lambda x: x.edge, reverse=True)
    return signals


def check_next_bucket_entry(
    buckets,
    station_data,
    existing_positions: list,
    total_exposure: float
) -> Optional[EntrySignal]:
    """
    Semak sama ada suhu menghampiri bucket SETERUSNYA.

    Contoh:
    - Dah ada position 12°C
    - Suhu sekarang 12.8°C
    - Bucket 13°C masih murah @ $0.15
    → Beli 13°C sekarang!
    """
    from config import NEXT_BUCKET_TEMP_TRIGGER

    existing_labels = {p.bucket_label for p in existing_positions}

    for bucket in buckets:
        if bucket.temp_label in existing_labels:
            continue

        yes_price = bucket.price_yes
        if yes_price <= 0.001 or yes_price >= 0.999:
            continue

        val, btype, unit = parse_bucket(bucket.temp_label)
        if val is None or btype != "exact":
            continue

        max_temp = station_data.max_temp_f if unit == "F" else station_data.max_temp_c

        # Semak sama ada suhu dalam julat trigger
        gap = val - max_temp
        if 0 < gap <= NEXT_BUCKET_TEMP_TRIGGER:
            # Suhu menghampiri bucket ini!
            prob = live_probability(max_temp, val, btype)
            edge = prob - yes_price

            if prob < 0.65 or edge < 0.15:
                continue

            ev, kelly_frac, bet_size, shares = calculate_entry(prob, yes_price, BANKROLL)
            if ev <= 0:
                continue

            if total_exposure + bet_size > MAX_EXPOSURE:
                continue

            logger.info(
                f"  🎯 NEXT BUCKET: suhu {max_temp:.1f}° mendekati "
                f"'{bucket.temp_label}' (gap: {gap:.1f}°)"
            )

            return EntrySignal(
                action       = "BUY",
                bucket_label = bucket.temp_label,
                bucket_val   = val,
                bucket_unit  = unit,
                token_id     = bucket.token_yes,
                market_id    = bucket.market_id,
                entry_price  = yes_price,
                true_prob    = prob,
                edge         = edge,
                ev           = ev,
                bet_size     = bet_size,
                shares       = shares,
                reason       = (
                    f"[NEXT BUCKET] Suhu {max_temp:.1f}° → '{bucket.temp_label}' "
                    f"(gap: {gap:.1f}°) | Kita={prob*100:.0f}%"
                )
            )

    return None
