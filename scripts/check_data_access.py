"""
Pre-Milestone 3 check: can this account read full-market (SIP) historical
daily bars, or only IEX? The design (Section 3) assumes SIP.

Run from the project root:
    python scripts/check_data_access.py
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
TEST_SYMBOLS = ["AAPL", "SPY"]
TEST_START = datetime(2016, 1, 4)   # earliest period the design relies on
TEST_END = datetime(2016, 1, 8)


def fetch_bars(client: StockHistoricalDataClient, feed: DataFeed):
    """Fetch one week of adjusted daily bars from the given feed."""
    request = StockBarsRequest(
        symbol_or_symbols=TEST_SYMBOLS,
        timeframe=TimeFrame.Day,
        start=TEST_START,
        end=TEST_END,
        adjustment=Adjustment.ALL,
        feed=feed,
    )
    return client.get_stock_bars(request).df


def main() -> int:
    if not config.ALPACA_API_KEY or not config.ALPACA_SECRET_KEY:
        print(f"Setup error: Alpaca keys not found in {config.ENV_FILE}")
        return 1

    client = StockHistoricalDataClient(config.ALPACA_API_KEY, config.ALPACA_SECRET_KEY)

    for feed in (DataFeed.SIP, DataFeed.IEX):
        print(f"\n--- {feed.value.upper()} feed ---")
        try:
            bars = fetch_bars(client, feed)
        except APIError as error:          # e.g. subscription does not permit SIP
            print(f"Rejected: {error}")
            continue
        except RequestException as error:  # no internet, proxy, timeout
            print(f"Could not reach Alpaca: {error.__class__.__name__}")
            return 1
        if bars.empty:
            print("No data returned.")
            continue
        print(f"Rows: {len(bars)}")
        print(bars[["close", "volume"]].round(2).to_string())

    print("\nSIP volume should be far larger than IEX volume (IEX is one exchange).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
