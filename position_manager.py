# ============================================================
#  position_manager.py — State machine untuk setiap position
#
#  States:
#  WATCHING       → Pantau, belum masuk
#  ENTERED        → Dah beli, tunggu suhu naik
#  SCALP_READY    → Suhu dah capai threshold, ready jual
#  HOLD_TO_RESOLVE→ Suhu turun balik, hold sampai resolve
#  SOLD           → Dah jual (scalp berjaya)
#  RESOLVED       → Market dah resolve
# ============================================================

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, List
from enum import Enum

logger = logging.getLogger(__name__)


class State(Enum):
    WATCHING        = "WATCHING"
    ENTERED         = "ENTERED"
    SCALP_READY     = "SCALP_READY"
    HOLD_TO_RESOLVE = "HOLD_TO_RESOLVE"
    SOLD            = "SOLD"
    RESOLVED        = "RESOLVED"


@dataclass
class Position:
    # Identity
    city: str
    date_str: str
    market_id: str
    bucket_label: str  # "12°C", "76-77°F", dll
    bucket_val: float  # Nilai integer/float
    bucket_unit: str   # "C" atau "F"
    token_yes: str

    # Entry
    entry_price: float
    entry_size: float    # USDC
    shares: float        # Berapa shares dibeli
    entry_time: str = field(default_factory=lambda: datetime.now().strftime("%H:%M:%S"))
    entry_max_temp: float = 0.0  # Max temp masa masuk

    # State
    state: State = State.ENTERED

    # Tracking
    peak_temp: float = 0.0        # Suhu tertinggi sejak masuk
    current_price: float = 0.0    # Harga YES sekarang
    scalp_trigger_temp: float = 0.0  # Suhu yang trigger scalp

    # Exit
    exit_price: float = 0.0
    exit_time: str = ""
    realised_pnl: float = 0.0

    # Next bucket tracking
    next_bucket_triggered: bool = False


@dataclass
class PositionManager:
    """
    Manage semua positions untuk semua bandar.
    """
    positions: Dict[str, List[Position]] = field(default_factory=dict)
    # Key: "Seoul_February 26" → list positions

    def get_positions(self, city: str, date_str: str) -> List[Position]:
        key = f"{city}_{date_str}"
        return self.positions.get(key, [])

    def get_active_positions(self, city: str, date_str: str) -> List[Position]:
        """Positions yang masih aktif (belum sold/resolved)."""
        return [
            p for p in self.get_positions(city, date_str)
            if p.state in (State.ENTERED, State.SCALP_READY, State.HOLD_TO_RESOLVE)
        ]

    def has_position_for_bucket(self, city: str, date_str: str, bucket: str) -> bool:
        active = self.get_active_positions(city, date_str)
        return any(p.bucket_label == bucket for p in active)

    def add_position(self, pos: Position):
        key = f"{pos.city}_{pos.date_str}"
        if key not in self.positions:
            self.positions[key] = []
        self.positions[key].append(pos)
        logger.info(
            f"  📌 Position baru: {pos.city} '{pos.bucket_label}' "
            f"@ ${pos.entry_price:.3f} | ${pos.entry_size:.2f} USDC"
        )

    def update_position(
        self,
        pos: Position,
        temp_now: float,
        max_temp: float,
        current_yes_price: float
    ) -> str:
        """
        Update state position berdasarkan suhu dan harga sekarang.

        Return: action yang perlu diambil
        "SELL"  → jual sekarang
        "HOLD"  → terus pegang
        "WATCH" → suhu belum sampai
        """
        from config import SCALP_TEMP_THRESHOLD, SCALP_PROFIT_TARGET, MIN_SELL_PRICE

        pos.current_price = current_yes_price

        # Track peak temp
        if max_temp > pos.peak_temp:
            pos.peak_temp = max_temp

        # Kira profit/loss sekarang
        unrealised_pnl = (current_yes_price - pos.entry_price) * pos.shares

        # ── Dah sold/resolved → skip ──────────────────
        if pos.state in (State.SOLD, State.RESOLVED):
            return "SKIP"

        # Tentukan threshold untuk scalp
        # Kalau bucket = "12°C" → jual bila suhu capai 12.5°C
        threshold = pos.bucket_val + SCALP_TEMP_THRESHOLD

        # ── ENTERED → monitor suhu ────────────────────
        if pos.state == State.ENTERED:
            if max_temp >= threshold:
                # Suhu dah lepasi bucket! Pasaran mungkin delay
                pos.state = State.SCALP_READY
                pos.scalp_trigger_temp = max_temp
                logger.info(
                    f"  🔥 SCALP READY: {pos.city} '{pos.bucket_label}' "
                    f"suhu capai {max_temp:.1f}°{pos.bucket_unit} "
                    f"(threshold: {threshold:.1f}°)"
                )

        # ── SCALP_READY → tunggu harga naik ──────────
        if pos.state == State.SCALP_READY:
            price_gain = current_yes_price - pos.entry_price

            # Jual kalau harga dah naik cukup
            if price_gain >= SCALP_PROFIT_TARGET and current_yes_price >= MIN_SELL_PRICE:
                logger.info(
                    f"  💰 JUAL! {pos.city} '{pos.bucket_label}' "
                    f"Entry: ${pos.entry_price:.3f} → Sekarang: ${current_yes_price:.3f} "
                    f"(+${price_gain:.3f}) | PnL: +${unrealised_pnl:.2f}"
                )
                return "SELL"

            # Suhu turun balik di bawah bucket — hold sampai resolve
            if max_temp < pos.bucket_val - 0.5:
                pos.state = State.HOLD_TO_RESOLVE
                logger.info(
                    f"  📉 Suhu turun: {pos.city} '{pos.bucket_label}' "
                    f"suhu {max_temp:.1f}° < {pos.bucket_val:.1f}° — HOLD TO RESOLVE"
                )
                return "HOLD"

            # Harga dah naik tapi belum capai target — tunggu
            if price_gain > 0:
                logger.info(
                    f"  ⏳ Tunggu: {pos.city} '{pos.bucket_label}' "
                    f"Harga: +${price_gain:.3f} (target: +${SCALP_PROFIT_TARGET:.2f}) "
                    f"Suhu: {max_temp:.1f}°"
                )
            return "HOLD"

        # ── HOLD_TO_RESOLVE → pegang sampai habis ────
        if pos.state == State.HOLD_TO_RESOLVE:
            # Kalau suhu naik balik ke atas bucket — boleh scalp semula
            if max_temp >= threshold and current_yes_price >= pos.entry_price + SCALP_PROFIT_TARGET:
                logger.info(
                    f"  🔄 Suhu naik semula! {pos.city} — JUAL"
                )
                pos.state = State.SCALP_READY
                return "SELL"
            return "HOLD"

        return "WATCH"

    def close_position(self, pos: Position, exit_price: float, reason: str):
        """Rekod position yang dah ditutup."""
        pos.exit_price  = exit_price
        pos.exit_time   = datetime.now().strftime("%H:%M:%S")
        pos.realised_pnl = (exit_price - pos.entry_price) * pos.shares
        pos.state       = State.SOLD

        result = "✅ UNTUNG" if pos.realised_pnl > 0 else "❌ RUGI"
        logger.info(
            f"  {result}: {pos.city} '{pos.bucket_label}' | "
            f"Entry: ${pos.entry_price:.3f} Exit: ${exit_price:.3f} | "
            f"PnL: ${pos.realised_pnl:.4f} | Sebab: {reason}"
        )

    def total_exposure(self) -> float:
        """Jumlah USDC yang sedang dalam market."""
        total = 0.0
        for positions in self.positions.values():
            for p in positions:
                if p.state in (State.ENTERED, State.SCALP_READY, State.HOLD_TO_RESOLVE):
                    total += p.entry_size
        return total

    def summary(self) -> dict:
        """Ringkasan semua positions."""
        all_pos = [p for ps in self.positions.values() for p in ps]
        active  = [p for p in all_pos if p.state in (State.ENTERED, State.SCALP_READY, State.HOLD_TO_RESOLVE)]
        sold    = [p for p in all_pos if p.state == State.SOLD]
        total_pnl = sum(p.realised_pnl for p in sold)

        return {
            "total":     len(all_pos),
            "active":    len(active),
            "sold":      len(sold),
            "total_pnl": total_pnl,
            "exposure":  self.total_exposure()
        }

    def reset_day(self):
        """Reset positions untuk hari baru."""
        self.positions = {}
        logger.info("🔄 Hari baru — positions reset")
