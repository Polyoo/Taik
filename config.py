# ============================================================
#  config.py — WEATHER SCALPING BOT
# ============================================================

PRIVATE_KEY    = "0xISI_PRIVATE_KEY_ANDA"
API_KEY        = "ISI_API_KEY_ANDA"
API_SECRET     = "ISI_API_SECRET_ANDA"
API_PASSPHRASE = "ISI_PASSPHRASE_ANDA"

TELEGRAM_BOT_TOKEN = "ISI_TOKEN_BOT_TELEGRAM_ANDA"
TELEGRAM_CHAT_ID   = "ISI_CHAT_ID_ANDA"

WU_API_KEY = "6532d6454b8aa370768e63d6ba5a832e"

# ── ICAO → PWS mapping ─────────────────────────────────────
ICAO_TO_PWS = {
    "RKSI": "IINCHE10",
    "EGLC": "ILONDO288",
    "KDAL": "KTXDALLA1276",
    "KATL": "KGAHAPEV1",
    "SAEZ": "IMONTEGR27",
    "KSEA": "KWASEATA17",
    "KMIA": "KFLHIALE117",
    "CYYZ": "IMISSI113",
    "LFPG": "IMITRY1",
    "NZWN": "IWGNLYAL3",
    "KORD": "KILBENSE15",
    "LTAC": "IANKAR46",
    "SBGR": "IGUARU18",
}

# ── Koordinat setiap bandar (untuk forecast) ───────────────
CITY_COORDS = {
    "Seoul":        (37.4602, 126.4407),
    "London":       (51.4775, 0.4614),
    "Dallas":       (32.8998, -97.0403),
    "Atlanta":      (33.6407, -84.4277),
    "Buenos-Aires": (-34.8222, -58.5358),
    "Seattle":      (47.4502, -122.3088),
    "Miami":        (25.7959, -80.2870),
    "Toronto":      (43.6777, -79.6248),
    "Paris":        (49.0097, 2.5479),
    "Wellington":   (-41.3272, 174.8052),
    "Chicago":      (41.9742, -87.9073),
    "Ankara":       (40.1281, 32.9951),
    "Sao-Paulo":    (-23.4356, -46.4731),
}

# ── Bandar yang Polymarket ada market ──────────────────────
CITIES = [
    "seoul", "london", "new-york", "dallas", "atlanta",
    "buenos-aires", "seattle", "miami", "toronto", "paris",
    "wellington", "chicago", "ankara", "sao-paulo"
]

DAYS_AHEAD = 2

# ── STRATEGY PARAMETERS ────────────────────────────────────
# Entry
MIN_EDGE_ENTRY      = 0.20   # Edge minimum untuk masuk position
MIN_CONFIDENCE_ENTRY = 0.70  # 70% yakin untuk masuk awal

# Scalp exit — jual bila ada profit
SCALP_PROFIT_TARGET  = 0.25  # Jual bila harga naik 25%+ dari entry
SCALP_TEMP_THRESHOLD = 0.5   # Jual bila suhu dah lepasi bucket + 0.5°

# Next bucket entry
NEXT_BUCKET_TEMP_TRIGGER = 0.8  # Beli bucket seterusnya bila suhu dlm 0.8° dari threshold

# Hold to resolve
HOLD_IF_LOSS_BELOW   = -0.10  # Kalau rugi < 10% — hold sampai resolve
MIN_SELL_PRICE       = 0.05   # Jangan jual kalau harga < $0.05

# Kelly
KELLY_FRACTION = 0.10
MIN_BET        = 5.0
MAX_BET        = 50.0
BANKROLL       = 100.0
MAX_EXPOSURE   = 80.0  # Maksimum USDC dalam market serentak

# ── MOD ────────────────────────────────────────────────────
DRY_RUN = True

# ── SCAN ───────────────────────────────────────────────────
SCAN_INTERVAL_SECONDS   = 60   # Scan setiap 1 minit (lebih kerap untuk scalping)
REPORT_INTERVAL_MINUTES = 60

# ── API ────────────────────────────────────────────────────
GAMMA_API_URL    = "https://gamma-api.polymarket.com"
POLYMARKET_HOST  = "https://clob.polymarket.com"
POLYGON_CHAIN_ID = 137
WU_API_URL       = "https://api.weather.com/v2/pws"
