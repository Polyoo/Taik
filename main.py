#!/usr/bin/env python3
# ============================================================
#  main.py — WEATHER SCALPING BOT
#
#  FLOW PENUH:
#  1. Pagi: Ambil forecast → cari bucket murah yang dijangka menang
#  2. Beli early → entry price rendah
#  3. Suhu naik → pasaran delay → harga naik → JUAL (scalp)
#  4. Suhu terus naik → beli bucket seterusnya
#  5. Suhu turun balik → hold sampai resolve
#  6. Non-stop, auto detect market baru setiap hari
# ============================================================

import time, logging, sys
from datetime import datetime, date
from config import (
    SCAN_INTERVAL_SECONDS, DRY_RUN, REPORT_INTERVAL_MINUTES,
    PRIVATE_KEY, CITY_COORDS
)
from market_scanner import fetch_all_weather_events
from pws import fetch_station
from forecast import get_forecast
from strategy import find_entry_signals, check_next_bucket_entry
from position_manager import PositionManager, Position, State
from executor import get_client, buy, sell, get_current_yes_price
from telegram_notify import (
    notify_started, notify_buy, notify_sell,
    notify_scalp_ready, notify_temp_reversed,
    notify_hourly, notify_stop
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("bot.log", encoding="utf-8")
    ]
)
logger = logging.getLogger(__name__)


def run():
    logger.info("=" * 60)
    logger.info("  🌍  WEATHER SCALPING BOT")
    logger.info("  Forecast → Entry awal → Scalp bila suhu naik")
    logger.info("=" * 60)
    logger.info(f"  Mod    : {'DRY RUN 🔵' if DRY_RUN else 'LIVE 🔴'}")
    logger.info(f"  Scan   : setiap {SCAN_INTERVAL_SECONDS}s")
    logger.info("=" * 60)

    client   = get_client() if "ISI" not in PRIVATE_KEY and not DRY_RUN else None
    pm       = PositionManager()

    # Event cache
    cached_events   = []
    last_fetch      = 0
    last_fetch_date = None
    REFRESH_INTERVAL = 1800  # 30 minit

    # Forecast cache
    forecasts = {}

    last_report = time.time()

    notify_started(DRY_RUN)
    logger.info("\n🤖 Bot berjalan... (Ctrl+C untuk henti)\n")

    try:
        while True:
            now   = time.time()
            today = date.today()

            logger.info(f"\n{'─'*60}")
            logger.info(f"  {datetime.now().strftime('%H:%M:%S %d/%m/%Y')}")
            logger.info(f"{'─'*60}")

            # ── Reset bila hari baru ───────────────────────
            if today != last_fetch_date:
                pm.reset_day()
                forecasts = {}
                cached_events = []

            # ── Refresh events ─────────────────────────────
            if not cached_events or now - last_fetch > REFRESH_INTERVAL:
                logger.info("🔄 Refresh weather events...")
                cached_events   = fetch_all_weather_events()
                last_fetch      = now
                last_fetch_date = today

                if not cached_events:
                    logger.warning("⚠️  Tiada events. Tunggu 5 minit...")
                    time.sleep(300)
                    continue

            # ── Ambil forecast untuk semua bandar ──────────
            for event in cached_events:
                if event.coords_key not in forecasts:
                    coords = CITY_COORDS.get(event.coords_key)
                    if coords:
                        fc = get_forecast(event.city, coords[0], coords[1])
                        if fc:
                            forecasts[event.coords_key] = fc

            # ══════════════════════════════════════════════
            #  SCAN SETIAP EVENT
            # ══════════════════════════════════════════════
            for event in cached_events:
                try:
                    # ── Ambil data live PWS ────────────────
                    station_data = fetch_station(event.station_code, event.wu_unit)
                    if station_data is None:
                        logger.warning(f"  ⚠️  {event.city} [{event.station_code}] offline")
                        continue

                    max_c = station_data.max_temp_c
                    max_f = station_data.max_temp_f
                    now_c = station_data.temp_now_c

                    logger.info(
                        f"  📍 {event.city} [{event.station_code}] "
                        f"MAX: {max_c}°C/{max_f}°F | Skrg: {now_c}°C"
                    )

                    forecast = forecasts.get(event.coords_key)
                    if forecast:
                        logger.info(
                            f"     🔮 Forecast High: "
                            f"{forecast.forecast_high_c}°C / {forecast.forecast_high_f}°F"
                        )

                    active_positions = pm.get_active_positions(event.city, event.date_str)

                    # ══════════════════════════════════════
                    #  STEP 1: UPDATE POSITIONS SEDIA ADA
                    # ══════════════════════════════════════
                    for pos in active_positions:
                        # Ambil harga YES sekarang
                        current_price = get_current_yes_price(pos.market_id)
                        if current_price <= 0:
                            current_price = pos.current_price or pos.entry_price

                        max_temp = max_f if pos.bucket_unit == "F" else max_c

                        # Update state machine
                        action = pm.update_position(pos, now_c, max_temp, current_price)

                        if action == "SELL":
                            # ── JUAL ──────────────────────
                            success, proceeds = sell(
                                client     = client,
                                token_id   = pos.token_yes,
                                shares     = pos.shares,
                                sell_price = current_price,
                                dry_run    = DRY_RUN
                            )
                            if success:
                                pnl = proceeds - pos.entry_size
                                pm.close_position(pos, current_price, "SCALP")
                                notify_sell(
                                    event.city, pos, current_price,
                                    pnl, "Scalp profit", DRY_RUN
                                )
                                logger.info(f"  💰 Scalp PnL: ${pnl:+.4f}")

                        elif action == "HOLD":
                            if pos.state == State.SCALP_READY:
                                notify_scalp_ready(
                                    event.city, pos, max_temp, current_price
                                )
                            elif pos.state == State.HOLD_TO_RESOLVE:
                                notify_temp_reversed(event.city, pos, max_temp)

                    # ══════════════════════════════════════
                    #  STEP 2: CARI ENTRY BARU
                    # ══════════════════════════════════════
                    active_positions = pm.get_active_positions(event.city, event.date_str)

                    # Semak next bucket dulu (priority tinggi — suhu tengah naik!)
                    next_signal = check_next_bucket_entry(
                        buckets          = event.buckets,
                        station_data     = station_data,
                        existing_positions = active_positions,
                        total_exposure   = pm.total_exposure()
                    )

                    if next_signal:
                        logger.info(
                            f"\n  🎯 NEXT BUCKET ENTRY: {event.city} "
                            f"'{next_signal.bucket_label}' @ ${next_signal.entry_price:.3f}"
                        )
                        success, _ = buy(
                            client     = client,
                            token_id   = next_signal.token_id,
                            amount_usdc = next_signal.bet_size,
                            dry_run    = DRY_RUN
                        )
                        if success:
                            pos = Position(
                                city           = event.city,
                                date_str       = event.date_str,
                                market_id      = next_signal.market_id,
                                bucket_label   = next_signal.bucket_label,
                                bucket_val     = next_signal.bucket_val,
                                bucket_unit    = next_signal.bucket_unit,
                                token_yes      = next_signal.token_id,
                                entry_price    = next_signal.entry_price,
                                entry_size     = next_signal.bet_size,
                                shares         = next_signal.shares,
                                entry_max_temp = max_f if next_signal.bucket_unit == "F" else max_c
                            )
                            pm.add_position(pos)
                            notify_buy(event.city, next_signal, DRY_RUN)

                    # Entry baru berdasarkan forecast / live data
                    entry_signals = find_entry_signals(
                        buckets            = event.buckets,
                        station_data       = station_data,
                        forecast           = forecast,
                        existing_positions = pm.get_active_positions(event.city, event.date_str),
                        total_exposure     = pm.total_exposure()
                    )

                    # Ambil signal terbaik je (edge tertinggi)
                    if entry_signals:
                        sig = entry_signals[0]
                        logger.info(
                            f"\n  🟢 ENTRY: {event.city} '{sig.bucket_label}' "
                            f"@ ${sig.entry_price:.3f} | "
                            f"Edge={sig.edge*100:.1f}% | ${sig.bet_size:.2f}"
                        )
                        success, _ = buy(
                            client      = client,
                            token_id    = sig.token_id,
                            amount_usdc = sig.bet_size,
                            dry_run     = DRY_RUN
                        )
                        if success:
                            pos = Position(
                                city           = event.city,
                                date_str       = event.date_str,
                                market_id      = sig.market_id,
                                bucket_label   = sig.bucket_label,
                                bucket_val     = sig.bucket_val,
                                bucket_unit    = sig.bucket_unit,
                                token_yes      = sig.token_id,
                                entry_price    = sig.entry_price,
                                entry_size     = sig.bet_size,
                                shares         = sig.shares,
                                entry_max_temp = max_f if sig.bucket_unit == "F" else max_c
                            )
                            pm.add_position(pos)
                            notify_buy(event.city, sig, DRY_RUN)

                except Exception as e:
                    logger.error(f"  ❌ Error {event.city}: {e}")
                    logger.exception("")
                    continue

            # ── Summary ────────────────────────────────────
            summary = pm.summary()
            logger.info(
                f"\n  📊 Active: {summary['active']} | "
                f"Closed: {summary['sold']} | "
                f"Exposure: ${summary['exposure']:.2f} | "
                f"PnL: ${summary['total_pnl']:+.4f}"
            )

            # ── Laporan sejam ──────────────────────────────
            if (time.time() - last_report) / 60 >= REPORT_INTERVAL_MINUTES:
                notify_hourly(summary, len(cached_events), DRY_RUN)
                last_report = time.time()

            logger.info(f"\n  ⏳ Seterusnya dalam {SCAN_INTERVAL_SECONDS}s...")
            time.sleep(SCAN_INTERVAL_SECONDS)

    except KeyboardInterrupt:
        logger.info("\n👋 Bot dihentikan")
        notify_stop(pm.summary(), DRY_RUN)
    except Exception as e:
        logger.critical(f"\n🚨 {e}")
        logger.exception("")
        sys.exit(1)


if __name__ == "__main__":
    run()
