"""
Milestone 3 check: which security does each ticker query really return?

A break date alone does not say whose prices Alpaca returns before it. This
script asks for the same past day through several symbol/asof combinations
and prints the raw close. Within a group, an equal close means the same
security; a different close means a different one.

asof = a date   resolve the symbol as of that day, following renames
asof = "-"      no mapping: whatever traded under that literal symbol

Run from the project root:
    python scripts/check_ticker_identity.py
"""

# ---- Imports ----------------------------------------------------------------
import sys
from datetime import datetime

import pandas as pd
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
TODAY = "2026-11-30"
NO_MAPPING = "-"

# (what the group tests, day to compare, [(symbol, asof), ...])
TEST_GROUPS = [
    ("IR: is today's IR linked to Gardner Denver (GDI) or old Ingersoll-Rand (now TT)?",
     "2020-02-27",
     [("IR", TODAY), ("IR", "2019-06-03"), ("IR", NO_MAPPING), ("TT", TODAY), ("GDI", "2019-06-03")]),
    ("UA: class A (now UAA) or class C (formerly UA.C)?",
     "2016-12-05",
     [("UA", TODAY), ("UA", "2016-06-01"), ("UA", NO_MAPPING), ("UAA", TODAY)]),
    ("DD: old DuPont, or DowDuPont (DWDP)?",
     "2017-08-30",
     [("DD", TODAY), ("DD", "2017-06-01"), ("DD", NO_MAPPING), ("DWDP", "2018-06-01"),
      ("DOW", TODAY), ("DOW", "2017-06-01")]),
    ("DOC: Healthpeak (formerly PEAK), or Physicians Realty?",
     "2023-06-30",
     [("DOC", TODAY), ("PEAK", "2023-06-30"), ("DOC", "2023-06-30"), ("DOC", NO_MAPPING)]),
    ("COR: Cencora (formerly ABC), or an earlier user of COR?",
     "2021-06-30",
     [("COR", TODAY), ("ABC", "2021-06-30"), ("COR", "2021-06-30"), ("COR", NO_MAPPING)]),
    ("P: Everpure (formerly PSTG), or an earlier user of P?",
     "2018-06-29",
     [("P", TODAY), ("PSTG", "2018-06-29"), ("P", "2018-06-29"), ("P", NO_MAPPING)]),
    ("Q: Quintiles IMS (now IQV), or Qnity?",
     "2017-10-31",
     [("Q", TODAY), ("Q", "2017-10-02"), ("Q", NO_MAPPING), ("IQV", TODAY)]),
    ("SNDK: old SanDisk, or the 2025 spin-off?",
     "2016-04-29",
     [("SNDK", TODAY), ("SNDK", "2016-04-01"), ("SNDK", NO_MAPPING)]),
    ("FOXA: known to be stitched. Does turning mapping off change anything?",
     "2019-03-15",
     [("FOXA", TODAY), ("FOXA", "2018-06-01"), ("FOXA", NO_MAPPING)]),
]


def fetch_closes(client, symbol: str, asof: str) -> pd.Series:
    """Raw daily closes for one symbol query, indexed by New York date."""
    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=HISTORY_START,
        end=HISTORY_END,
        adjustment=Adjustment.RAW,
        feed=DataFeed.SIP,
        asof=asof,
    )
    bars = client.get_stock_bars(request).df
    if bars.empty:
        return pd.Series(dtype=float)
    timestamps = bars.index.get_level_values("timestamp").tz_convert("America/New_York")
    return pd.Series(bars["close"].to_numpy(), index=timestamps.tz_localize(None).normalize())


def describe(closes: pd.Series, compare_day: str) -> str:
    """Close on the comparison day, date range, and the longest gap in trading."""
    if closes.empty:
        return "NO DATA"
    close = closes.get(pd.Timestamp(compare_day))
    close_text = "      none" if close is None else f"{close:>10.2f}"
    gaps = closes.index.to_series().diff().dt.days
    gap_text = ""
    if gaps.max() > 10:   # longer than any holiday closure
        gap_end = gaps.idxmax()
        gap_text = f"   gap of {int(gaps.max())} days ending {gap_end.date()}"
    return f"{close_text}   {closes.index[0].date()} to {closes.index[-1].date()}{gap_text}"


def main() -> int:
    if not config.ALPACA_API_KEY or not config.ALPACA_SECRET_KEY:
        print(f"Setup error: Alpaca keys not found in {config.ENV_FILE}")
        return 1

    client = StockHistoricalDataClient(config.ALPACA_API_KEY, config.ALPACA_SECRET_KEY)

    for question, compare_day, queries in TEST_GROUPS:
        print(f"\n{question}\n  raw close on {compare_day}, then date range")
        for symbol, asof in queries:
            label = f"{symbol} (asof {'off' if asof == NO_MAPPING else asof})"
            try:
                print(f"  {label:<24}{describe(fetch_closes(client, symbol, asof), compare_day)}")
            except APIError as error:
                print(f"  {label:<24}Rejected: {error}")
            except RequestException as error:
                print(f"  Could not reach Alpaca: {error.__class__.__name__}")
                return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
