# ============================================================
#  executor.py — Execute BUY dan SELL orders
# ============================================================

import logging
from config import PRIVATE_KEY, API_KEY, API_SECRET, API_PASSPHRASE, POLYMARKET_HOST, POLYGON_CHAIN_ID, DRY_RUN

logger = logging.getLogger(__name__)

try:
    from py_clob_client.client import ClobClient
    from py_clob_client.clob_types import ApiCreds, MarketOrderArgs, OrderType, Side
    CLOB_OK = True
except ImportError:
    CLOB_OK = False
    logger.warning("py-clob-client tidak dipasang")


def get_client():
    if not CLOB_OK or "ISI" in PRIVATE_KEY:
        return None
    try:
        creds = ApiCreds(api_key=API_KEY, api_secret=API_SECRET, api_passphrase=API_PASSPHRASE)
        client = ClobClient(host=POLYMARKET_HOST, chain_id=POLYGON_CHAIN_ID, key=PRIVATE_KEY, creds=creds)
        logger.info("✅ CLOB connected!")
        return client
    except Exception as e:
        logger.error(f"❌ CLOB: {e}")
        return None


def buy(client, token_id: str, amount_usdc: float, dry_run: bool) -> tuple[bool, float]:
    """
    Beli YES token.
    Return: (success, actual_price)
    """
    if dry_run:
        logger.info(f"  [SIM] BUY ${amount_usdc:.2f} token {token_id[:8]}...")
        return True, amount_usdc

    if client is None:
        return False, 0

    try:
        order  = client.create_market_order(
            MarketOrderArgs(token_id=token_id, amount=amount_usdc, side=Side.BUY)
        )
        resp   = client.post_order(order, OrderType.FOK)
        success = resp and resp.get("status") == "matched"
        if success:
            logger.info(f"  ✅ BUY berjaya!")
        else:
            logger.warning(f"  ⚠️  BUY tidak diisi: {resp}")
        return success, amount_usdc
    except Exception as e:
        logger.error(f"  ❌ BUY error: {e}")
        return False, 0


def sell(client, token_id: str, shares: float, sell_price: float, dry_run: bool) -> tuple[bool, float]:
    """
    Jual YES token yang dipegang.
    Return: (success, proceeds_usdc)
    """
    proceeds = round(shares * sell_price, 4)

    if dry_run:
        logger.info(f"  [SIM] SELL {shares:.2f} shares @ ${sell_price:.3f} = ${proceeds:.4f}")
        return True, proceeds

    if client is None:
        return False, 0

    try:
        # Jual = Side.SELL dengan token yang sama
        order  = client.create_market_order(
            MarketOrderArgs(token_id=token_id, amount=shares, side=Side.SELL)
        )
        resp   = client.post_order(order, OrderType.FOK)
        success = resp and resp.get("status") == "matched"
        if success:
            logger.info(f"  ✅ SELL berjaya! ${proceeds:.4f} USDC")
        else:
            logger.warning(f"  ⚠️  SELL tidak diisi: {resp}")
        return success, proceeds
    except Exception as e:
        logger.error(f"  ❌ SELL error: {e}")
        return False, 0


def get_current_yes_price(market_id: str) -> float:
    """
    Ambil harga YES semasa dari Polymarket.
    """
    import requests
    try:
        r = requests.get(
            f"https://gamma-api.polymarket.com/markets/{market_id}",
            timeout=10
        )
        if r.status_code == 200:
            import json
            data = r.json()
            prices = json.loads(data.get("outcomePrices", "[0.5, 0.5]"))
            return float(prices[0])
    except Exception as e:
        logger.debug(f"Get price error: {e}")
    return 0.5
