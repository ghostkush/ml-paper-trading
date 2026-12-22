"""
Broker connection: the only module that talks to Alpaca's Trading API.

Every other part of the project gets its client from here, so the
paper-only safeguard is enforced in exactly one place.
"""

# ---- Imports ----------------------------------------------------------------
from alpaca.trading.client import TradingClient

from trader import config


def get_trading_client() -> TradingClient:
    """Return an authenticated Alpaca client pointed at the PAPER endpoint."""
    if not config.PAPER_TRADING:
        raise RuntimeError("This project is paper-only. PAPER_TRADING must be True.")

    if not config.ALPACA_API_KEY or not config.ALPACA_SECRET_KEY:
        raise RuntimeError(
            f"Alpaca keys not found. Copy .env.example to .env at "
            f"{config.ENV_FILE} and fill in your PAPER keys."
        )

    # paper=True routes every request to paper-api.alpaca.markets.
    # Live keys are rejected by the paper endpoint, a second safeguard.
    return TradingClient(
        api_key=config.ALPACA_API_KEY,
        secret_key=config.ALPACA_SECRET_KEY,
        paper=True,
    )
