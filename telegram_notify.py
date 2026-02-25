# ============================================================
#  telegram_notify.py
# ============================================================

import requests, logging
from datetime import datetime
from config import TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID

logger = logging.getLogger(__name__)


def send(msg, silent=False):
    if "ISI" in TELEGRAM_BOT_TOKEN:
        return False
    try:
        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": msg,
                  "parse_mode": "HTML", "disable_notification": silent},
            timeout=10
        )
        return r.status_code == 200
    except Exception as e:
        logger.warning(f"Telegram: {e}")
        return False


def notify_started(dry_run):
    send(
        f"🌍 <b>WEATHER SCALPING BOT DIMULAKAN</b>\n{'━'*30}\n"
        f"📋 Mod     : {'🔵 DRY RUN' if dry_run else '🔴 LIVE'}\n"
        f"🧠 Strategy: Forecast → Entry awal → Scalp bila suhu naik\n"
        f"🔄 Interval: 60 saat\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
    )


def notify_buy(city, signal, dry_run):
    mode = "[SIM]" if dry_run else "[LIVE]"
    send(
        f"🟢 <b>{mode} MASUK POSITION</b>\n{'━'*30}\n"
        f"📍 <b>{city}</b>\n"
        f"🎲 Bucket  : <b>{signal.bucket_label}</b>\n"
        f"💵 Beli    : <b>${signal.entry_price:.3f}</b> | ${signal.bet_size:.2f} USDC\n"
        f"🧮 Prob    : {signal.true_prob*100:.0f}% | Edge: {signal.edge*100:.1f}%\n"
        f"🧠 {signal.reason[:80]}\n"
        f"⏰ {datetime.now().strftime('%H:%M:%S')}"
    )


def notify_sell(city, pos, exit_price, pnl, reason, dry_run):
    mode  = "[SIM]" if dry_run else "[LIVE]"
    emoji = "💰" if pnl > 0 else "📉"
    send(
        f"{emoji} <b>{mode} JUAL POSITION</b>\n{'━'*30}\n"
        f"📍 <b>{city}</b> — {pos.bucket_label}\n"
        f"📊 Entry: ${pos.entry_price:.3f} → Exit: ${exit_price:.3f}\n"
        f"💵 PnL: <b>${pnl:+.4f} USDC</b>\n"
        f"📝 Sebab: {reason}\n"
        f"⏰ {datetime.now().strftime('%H:%M:%S')}"
    )


def notify_scalp_ready(city, pos, max_temp, current_price):
    send(
        f"🔥 <b>SCALP READY!</b>\n{'━'*30}\n"
        f"📍 <b>{city}</b> — {pos.bucket_label}\n"
        f"🌡️ Suhu sekarang: <b>{max_temp:.1f}°</b>\n"
        f"💵 Entry: ${pos.entry_price:.3f} → Sekarang: ${current_price:.3f}\n"
        f"⏳ Tunggu pasaran delay update harga...",
        silent=True
    )


def notify_temp_reversed(city, pos, max_temp):
    send(
        f"📉 <b>SUHU TURUN — HOLD TO RESOLVE</b>\n"
        f"📍 {city} — {pos.bucket_label}\n"
        f"🌡️ MAX: {max_temp:.1f}° (bucket: {pos.bucket_val}°)\n"
        f"⏳ Hold sampai market resolve",
        silent=True
    )


def notify_hourly(summary, events_count, dry_run):
    send(
        f"📊 <b>LAPORAN SEJAM — {datetime.now().strftime('%H:%M %d/%m')}</b>\n{'━'*30}\n"
        f"📋 Mod         : {'🔵 DRY RUN' if dry_run else '🔴 LIVE'}\n"
        f"🌍 Events      : <b>{events_count}</b>\n{'━'*30}\n"
        f"📌 Active pos  : <b>{summary['active']}</b>\n"
        f"✅ Closed pos  : <b>{summary['sold']}</b>\n"
        f"💵 Exposure    : <b>${summary['exposure']:.2f} USDC</b>\n"
        f"💰 Realised PnL: <b>${summary['total_pnl']:+.4f} USDC</b>\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
    )


def notify_stop(summary, dry_run):
    send(
        f"🛑 <b>BOT DIHENTIKAN</b>\n"
        f"{'DRY RUN' if dry_run else 'LIVE'}\n"
        f"Positions: {summary['total']} | PnL: ${summary['total_pnl']:+.4f}\n"
        f"⏰ {datetime.now().strftime('%d/%m/%Y %H:%M:%S')}"
    )
