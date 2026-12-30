"""
Milestone 3 check: how does Alpaca resolve renamed, reused and delisted
tickers? The answer decides how the pipeline links membership to prices.

Each case requests 2016-2026 daily bars for one symbol, with `asof` set to
a date when that symbol meant a specific company, and prints what came back.

Run from the project root:
    python scripts/check_symbol_history.py
"""

# ---- Imports ----------------------------------------------------------------
import sys
from datetime import datetime

from alpaca.common.exceptions import APIError
from alpaca.data.enums import Adjustment, DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from requests.exceptions import RequestException

from trader import config

# ---- Settings ---------------------------------------------------------------
HISTORY_START = datetime(2016, 1, 1)
HISTORY_END = datetime(2026, 12, 1)

# (symbol, asof date or None for today, what we expect to learn)
TEST_CASES = [
    ("META", None,         "Rename: does today's META include the FB years (pre-2022)?"),
    ("FB",   "2022-06-01", "Rename: does old FB, resolved as of 2022, return the same company?"),
    ("TWTR", "2022-10-01", "Delisted: does Twitter's history exist after it was taken private?"),
    ("SIVB", "2023-03-01", "Delisted after failure: does Silicon Valley Bank's history exist?"),
    ("FOXA", "2018-06-01", "Reused ticker: as of 2018, FOXA meant Twenty-First Century Fox"),
    ("FOXA", None,         "Reused ticker: today FOXA means Fox Corp (listed 2019)"),
]


def fetch_history(client, symbol: str, asof: str | None):
    """Return adjusted daily bars for one symbol, resolved as of `asof`."""
    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=HISTORY_START,
        end=HISTORY_END,
        adjustment=Adjustment.ALL,
        feed=DataFeed.SIP,
        asof=asof,
    )
    return client.get_stock_bars(request).df


def describe(bars) -> str:
    """One-line summary: row count, first and last trading day."""
    if bars.empty:
        return "NO DATA"
    dates = bars.index.get_level_values("timestamp")
    return f"{len(bars):>5} rows   {dates.min().date()} to {dates.max().date()}"


def main() -> int:
    if not config.ALPACA_API_KEY or not config.ALPACA_SECRET_KEY:
        print(f"Setup error: Alpaca keys not found in {config.ENV_FILE}")
        return 1

    client = StockHistoricalDataClient(config.ALPACA_API_KEY, config.ALPACA_SECRET_KEY)

    for symbol, asof, question in TEST_CASES:
        print(f"\n{symbol} (asof {asof or 'today'}): {question}")
        try:
            print(f"  {describe(fetch_history(client, symbol, asof))}")
        except APIError as error:
            print(f"  Rejected: {error}")
        except RequestException as error:
            print(f"  Could not reach Alpaca: {error.__class__.__name__}")
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
