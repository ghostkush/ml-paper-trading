"""
Tests for the membership logic (design doc, Section 2), on small made-up
periods, so they run offline. The committed reviews file is also checked.
"""

# ---- Imports ----------------------------------------------------------------
import pandas as pd
import pytest

from trader import config
from trader.data.checks import DataCheckError, check_universe
from trader.data.membership import (
    add_lookup_fields,
    apply_reviews,
    build_universe,
    check_against_snapshots,
    check_all_reviewed,
    find_review_candidates,
    load_ticker_reviews,
)


# ---- Helpers ----------------------------------------------------------------
def make_periods(*rows: tuple) -> pd.DataFrame:
    """Build periods from (ticker, start_date, end_date) tuples."""
    periods = pd.DataFrame(rows, columns=["ticker", "start_date", "end_date"])
    return periods.assign(start_date=pd.to_datetime(periods["start_date"]),
                          end_date=pd.to_datetime(periods["end_date"]))


def make_reviews(*rows: tuple) -> pd.DataFrame:
    """Build reviews from (ticker, action, effective_date) tuples."""
    reviews = pd.DataFrame(rows, columns=["ticker", "action", "effective_date"])
    return reviews.assign(effective_date=pd.to_datetime(reviews["effective_date"]))


def make_second_source(*rows: tuple) -> pd.DataFrame:
    """Build second-source records from (symbol, opt_in) tuples."""
    records = pd.DataFrame(rows, columns=["symbol", "opt_in"])
    return records.assign(opt_in=pd.to_datetime(records["opt_in"]))


# ---- Weekly universe --------------------------------------------------------
def test_membership_starts_on_start_date_and_excludes_end_date():
    periods = add_lookup_fields(make_periods(("AAA", "2020-01-10", "2020-01-24")),
                                pd.Timestamp("2026-12-21"))
    fridays = pd.Series(pd.to_datetime(["2020-01-03", "2020-01-10", "2020-01-17", "2020-01-24"]))
    universe = build_universe(periods, fridays)
    assert universe["signal_date"].dt.strftime("%m-%d").to_list() == ["01-10", "01-17"]


def test_lookup_date_is_last_day_or_source_date():
    periods = add_lookup_fields(
        make_periods(("OLD", "2013-12-23", "2022-06-09"), ("NEW", "2022-06-09", None)),
        pd.Timestamp("2026-12-21"))
    assert periods["lookup_date"].to_list() == [pd.Timestamp("2022-06-08"), pd.Timestamp("2026-12-21")]
    assert periods["period_id"].to_list() == ["OLD_2013-12-23", "NEW_2022-06-09"]


# ---- Reviewed cases ---------------------------------------------------------
def test_split_divides_the_period_without_cutting_prices():
    periods = apply_reviews(make_periods(("IR", "2010-11-17", None)),
                            make_reviews(("IR", "split", "2020-03-02")))
    assert periods["start_date"].to_list() == [pd.Timestamp("2010-11-17"), pd.Timestamp("2020-03-02")]
    assert periods.loc[0, "end_date"] == pd.Timestamp("2020-03-02")
    assert pd.isna(periods.loc[1, "end_date"])
    assert periods[["history_start", "history_end"]].isna().all(axis=None)


def test_cut_stops_prices_on_both_sides():
    periods = apply_reviews(make_periods(("FOXA", "2013-07-01", None)),
                            make_reviews(("FOXA", "cut", "2019-03-19")))
    cut_date = pd.Timestamp("2019-03-19")
    assert len(periods) == 2
    assert periods.loc[0, "history_end"] == cut_date and pd.isna(periods.loc[0, "history_start"])
    assert periods.loc[1, "history_start"] == cut_date and pd.isna(periods.loc[1, "history_end"])


def test_cut_between_two_periods_adds_no_period():
    periods = apply_reviews(
        make_periods(("DOW", "1996-01-02", "2017-09-01"), ("DOW", "2019-04-02", None)),
        make_reviews(("DOW", "cut", "2019-04-02")))
    assert len(periods) == 2
    assert periods.loc[1, "history_start"] == pd.Timestamp("2019-04-02")


def test_review_that_matches_nothing_fails():
    with pytest.raises(DataCheckError):
        apply_reviews(make_periods(("IR", "2010-11-17", None)),
                      make_reviews(("IR", "split", "2002-03-02")))


# ---- Cross-check ------------------------------------------------------------
def test_candidates_are_late_joiners_and_returning_tickers():
    periods = make_periods(
        ("LATE", "2010-01-04", None),       # second source: joined in 2019
        ("SAME", "2018-01-02", None),       # sources agree within a few days
        ("BACK", "2015-01-02", "2017-09-01"), ("BACK", "2019-06-03", None))
    second_source = make_second_source(("LATE", "2019-03-19"), ("SAME", "2018-01-05"),
                                       ("BACK", "1976-07-01"))
    assert find_review_candidates(periods, second_source) == {"LATE", "BACK"}


def test_unreviewed_candidate_fails():
    reviews = make_reviews(("FOXA", "cut", "2019-03-19"))
    check_all_reviewed({"FOXA"}, reviews)
    with pytest.raises(DataCheckError, match="NEW"):
        check_all_reviewed({"FOXA", "NEW"}, reviews)


# ---- Universe checks --------------------------------------------------------
def make_week(tickers: list[str]) -> pd.DataFrame:
    return pd.DataFrame({"signal_date": pd.Timestamp("2020-01-10"), "ticker": tickers})


def test_member_count_and_duplicates_are_checked():
    enough = [f"T{number}" for number in range(config.MIN_WEEKLY_MEMBERS)]
    check_universe(make_week(enough))
    with pytest.raises(DataCheckError, match="outside"):
        check_universe(make_week(enough[:-1]))
    with pytest.raises(DataCheckError, match="twice"):
        check_universe(make_week(enough + ["T0"]))


def test_disagreement_with_snapshots_fails():
    snapshots = pd.Series([["AAA", "BBB"], ["AAA"]],
                          index=pd.to_datetime(["2020-01-06", "2020-01-13"]))
    check_against_snapshots(make_week(["AAA", "BBB"]), snapshots)
    with pytest.raises(DataCheckError, match="BBB"):
        check_against_snapshots(make_week(["AAA"]), snapshots)


# ---- Committed reviews file -------------------------------------------------
def test_reviews_file_is_well_formed():
    reviews = load_ticker_reviews()
    assert reviews["ticker"].is_unique
    assert reviews["action"].isin(["cut", "split", "none"]).all()
    assert reviews["reason"].notna().all()
    has_date = reviews["effective_date"].notna()
    assert (has_date == (reviews["action"] != "none")).all()
