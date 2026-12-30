"""
Trading calendar: trading days from Alpaca, and the weekly schedule of
signal and execution dates (design doc, Section 7).

The schedule logic is a pure function with no network or file access, so
the holiday rules can be tested offline.
"""

# ---- Imports ----------------------------------------------------------------
from datetime import date, time, timedelta

import pandas as pd
from alpaca.trading.requests import GetCalendarRequest

from trader import config
from trader.broker import get_trading_client

# Regular NYSE close; earlier closes mark half days (relevant to the
# market-on-close order cutoff in Milestone 5).
REGULAR_CLOSE = time(16, 0)


def fetch_trading_days(start: date, end: date) -> pd.DataFrame:
    """Download trading sessions from Alpaca: one row per trading day."""
    sessions = get_trading_client().get_calendar(GetCalendarRequest(start=start, end=end))
    return pd.DataFrame({
        "date": pd.to_datetime([session.date for session in sessions]),
        "early_close": [session.close.time() < REGULAR_CLOSE for session in sessions],
    })


def load_trading_days(refresh: bool = False) -> pd.DataFrame:
    """Return cached trading days, downloading them if missing or on refresh."""
    if refresh or not config.CALENDAR_FILE.exists():
        end = config.DATA_END + timedelta(days=config.CALENDAR_LOOKAHEAD_DAYS)
        trading_days = fetch_trading_days(config.DATA_START, end)
        config.CALENDAR_FILE.parent.mkdir(parents=True, exist_ok=True)
        trading_days.to_parquet(config.CALENDAR_FILE, index=False)
    return pd.read_parquet(config.CALENDAR_FILE)


def build_weekly_schedule(trading_days: pd.Series) -> pd.DataFrame:
    """
    Build one row per week from a list of trading days.

    signal_date          last trading day of the week (Friday, or Thursday
                         when Friday is a holiday): the data cutoff
    execution_date       first trading day after the signal date (Monday, or
                         Tuesday when Monday is a holiday): trades fill at close
    next_execution_date  the following week's execution date: where this
                         week's label period ends (missing for the last week)
    """
    days = pd.Series(pd.to_datetime(trading_days)).drop_duplicates().sort_values().reset_index(drop=True)

    # Weeks run Monday to Sunday; the signal is each week's last trading day.
    signal_dates = days.groupby(days.dt.to_period("W-SUN")).max().to_numpy()

    # Execution is the next trading day after each signal date. The final
    # signal date may have no later trading day in the data; it is dropped.
    next_day_position = days.searchsorted(signal_dates, side="right")
    has_next_day = next_day_position < len(days)

    schedule = pd.DataFrame({
        "signal_date": signal_dates[has_next_day],
        "execution_date": days.to_numpy()[next_day_position[has_next_day]],
    })
    schedule["next_execution_date"] = schedule["execution_date"].shift(-1)
    return schedule


def load_weekly_schedule(refresh: bool = False) -> pd.DataFrame:
    """Weekly schedule for the research window (signal dates up to DATA_END)."""
    schedule = build_weekly_schedule(load_trading_days(refresh)["date"])
    in_window = schedule["signal_date"] <= pd.Timestamp(config.DATA_END)
    return schedule[in_window].reset_index(drop=True)
