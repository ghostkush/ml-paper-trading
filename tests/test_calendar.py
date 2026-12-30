"""
Tests for the weekly schedule (design doc, Section 7), on a synthetic 2024
calendar with the real NYSE holidays, so they run offline.
"""

# ---- Imports ----------------------------------------------------------------
import pandas as pd
import pytest

from trader.data.calendar import build_weekly_schedule

# ---- Test data --------------------------------------------------------------
NYSE_HOLIDAYS_2024 = [
    "2024-01-01", "2024-01-15", "2024-02-19", "2024-03-29", "2024-05-27",
    "2024-06-19", "2024-07-04", "2024-09-02", "2024-11-28", "2024-12-25",
]


@pytest.fixture
def schedule_2024() -> pd.DataFrame:
    """Weekly schedule built from 2024 weekdays minus NYSE holidays."""
    weekdays = pd.bdate_range("2024-01-01", "2024-12-31")
    trading_days = weekdays.difference(pd.to_datetime(NYSE_HOLIDAYS_2024))
    return build_weekly_schedule(pd.Series(trading_days))


def row_for_signal(schedule: pd.DataFrame, signal_date: str) -> pd.Series:
    """Return the single schedule row with the given signal date."""
    rows = schedule[schedule["signal_date"] == pd.Timestamp(signal_date)]
    assert len(rows) == 1, f"expected one row for {signal_date}, found {len(rows)}"
    return rows.iloc[0]


# ---- Holiday rules ----------------------------------------------------------
def test_regular_week_signals_friday_executes_monday(schedule_2024):
    row = row_for_signal(schedule_2024, "2024-04-12")
    assert row["execution_date"] == pd.Timestamp("2024-04-15")


def test_good_friday_moves_signal_to_thursday(schedule_2024):
    row = row_for_signal(schedule_2024, "2024-03-28")
    assert row["execution_date"] == pd.Timestamp("2024-04-01")


def test_monday_holiday_moves_execution_to_tuesday(schedule_2024):
    row = row_for_signal(schedule_2024, "2024-05-24")
    assert row["execution_date"] == pd.Timestamp("2024-05-28")


# ---- Structural guarantees --------------------------------------------------
def test_execution_always_after_signal(schedule_2024):
    assert (schedule_2024["execution_date"] > schedule_2024["signal_date"]).all()


def test_one_row_per_week_in_order(schedule_2024):
    assert schedule_2024["signal_date"].is_monotonic_increasing
    assert schedule_2024["signal_date"].is_unique


def test_label_period_chains_to_next_week(schedule_2024):
    next_executions = schedule_2024["next_execution_date"].iloc[:-1].reset_index(drop=True)
    following_executions = schedule_2024["execution_date"].iloc[1:].reset_index(drop=True)
    assert next_executions.equals(following_executions)
    assert pd.isna(schedule_2024["next_execution_date"].iloc[-1])


def test_unsorted_and_duplicated_input_gives_same_schedule(schedule_2024):
    weekdays = pd.bdate_range("2024-01-01", "2024-12-31")
    trading_days = weekdays.difference(pd.to_datetime(NYSE_HOLIDAYS_2024))
    messy_input = pd.Series(list(trading_days[::-1]) + list(trading_days[:10]))
    pd.testing.assert_frame_equal(build_weekly_schedule(messy_input), schedule_2024)
