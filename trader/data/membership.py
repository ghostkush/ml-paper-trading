"""
S&P 500 membership: from the pinned source to a weekly point-in-time universe
(design doc, Section 2).

A membership period is one unbroken stretch of one ticker in the index. Each
period carries what the price step needs to fetch the right company:

lookup_date     last day of the period; Alpaca resolves the ticker as of it
history_start   first day whose prices belong to this company (missing: no cut)
history_end     first day whose prices no longer do (missing: no cut)

The logic is in pure functions, so it can be tested offline.
"""

# ---- Imports ----------------------------------------------------------------
from urllib.parse import quote

import index_constitution
import pandas as pd
import requests

from trader import config
from trader.data.checks import DataCheckError, check_universe

# The two sources often disagree by a few days on when a stock joined; only a
# larger difference suggests that a ticker changed hands.
JOIN_DATE_TOLERANCE = pd.Timedelta(days=30)
DOWNLOAD_TIMEOUT_SECONDS = 30


# ---- Loading ----------------------------------------------------------------
def load_source_file(file_name: str, refresh: bool = False) -> pd.DataFrame:
    """Return one CSV from the pinned membership source, cached on disk."""
    cached_file = config.MEMBERSHIP_RAW_DIR / config.MEMBERSHIP_COMMIT[:7] / file_name
    if refresh or not cached_file.exists():
        response = requests.get(f"{config.MEMBERSHIP_URL}/{quote(file_name)}",
                                timeout=DOWNLOAD_TIMEOUT_SECONDS)
        response.raise_for_status()
        cached_file.parent.mkdir(parents=True, exist_ok=True)
        cached_file.write_bytes(response.content)
    # Only empty cells are missing: a ticker spelled "NA" must stay text.
    return pd.read_csv(cached_file, keep_default_na=False, na_values=[""])


def load_source_periods(refresh: bool = False) -> pd.DataFrame:
    """Membership periods inside the research window. end_date is exclusive."""
    periods = load_source_file(config.PERIODS_SOURCE_NAME, refresh)
    for column in ("start_date", "end_date"):
        periods[column] = pd.to_datetime(periods[column])
    ended_before_window = periods["end_date"] <= pd.Timestamp(config.DATA_START)
    return periods[~ended_before_window].reset_index(drop=True)


def load_snapshots(refresh: bool = False) -> pd.Series:
    """Full member lists by date, from the source's second file."""
    snapshots = load_source_file(config.SNAPSHOTS_SOURCE_NAME, refresh)
    dates = pd.to_datetime(snapshots["date"])
    return pd.Series(snapshots["tickers"].str.split(",").to_list(), index=dates).sort_index()


def load_ticker_reviews() -> pd.DataFrame:
    """Hand-reviewed ticker cases: one row per ticker."""
    return pd.read_csv(config.TICKER_REVIEWS_FILE, parse_dates=["effective_date"])


# ---- Cross-check ------------------------------------------------------------
def find_review_candidates(periods: pd.DataFrame, second_source: pd.DataFrame) -> set[str]:
    """
    Tickers that may have changed hands inside the research window.

    1. The second source says today's company joined well after our source's
       period began, so the period may cover two companies.
    2. The ticker left the index and came back, perhaps as another company.
    """
    merged = periods.merge(second_source, left_on="ticker", right_on="symbol")
    joined_late = (
        (merged["opt_in"] > merged["start_date"] + JOIN_DATE_TOLERANCE)
        & (merged["opt_in"] >= pd.Timestamp(config.DATA_START))
    )
    came_back = periods["ticker"].duplicated()
    return set(merged.loc[joined_late, "ticker"]) | set(periods.loc[came_back, "ticker"])


def check_all_reviewed(candidates: set[str], reviews: pd.DataFrame) -> None:
    """Fail the build if any candidate has not been reviewed by hand."""
    unreviewed = sorted(candidates - set(reviews["ticker"]))
    if unreviewed:
        raise DataCheckError(
            f"Tickers that may have changed hands: {unreviewed}. "
            f"Review each one and add it to {config.TICKER_REVIEWS_FILE.name}."
        )


# ---- Building ---------------------------------------------------------------
def apply_reviews(periods: pd.DataFrame, reviews: pd.DataFrame) -> pd.DataFrame:
    """
    Apply the reviewed cases to the membership periods.

    split   two companies share one period: divide it at the date. The as-of
            lookup returns the right prices for each part.
    cut     also stop prices from crossing the date, because the lookup
            returns one series covering two securities.
    """
    periods = periods.assign(history_start=pd.NaT, history_end=pd.NaT).astype(
        {"history_start": periods["start_date"].dtype, "history_end": periods["start_date"].dtype})

    for review in reviews[reviews["action"].isin(["split", "cut"])].itertuples():
        same_ticker = periods["ticker"] == review.ticker
        crosses_date = (
            same_ticker
            & (periods["start_date"] < review.effective_date)
            & (periods["end_date"].isna() | (periods["end_date"] > review.effective_date))
        )
        if not same_ticker.any() or (review.action == "split" and not crosses_date.any()):
            raise DataCheckError(f"Review of {review.ticker} does not match any membership period")

        later_part = periods[crosses_date].assign(start_date=review.effective_date)
        periods.loc[crosses_date, "end_date"] = review.effective_date
        periods = pd.concat([periods, later_part], ignore_index=True)

        if review.action == "cut":
            same_ticker = periods["ticker"] == review.ticker
            is_later = periods["start_date"] >= review.effective_date
            periods.loc[same_ticker & is_later, "history_start"] = review.effective_date
            periods.loc[same_ticker & ~is_later, "history_end"] = review.effective_date

    return periods.sort_values(["ticker", "start_date"], ignore_index=True)


def add_lookup_fields(periods: pd.DataFrame, source_date: pd.Timestamp) -> pd.DataFrame:
    """Add period_id and the date on which Alpaca should resolve the ticker."""
    last_day = periods["end_date"] - pd.Timedelta(days=1)
    return periods.assign(
        period_id=periods["ticker"] + "_" + periods["start_date"].dt.strftime("%Y-%m-%d"),
        lookup_date=last_day.fillna(source_date),   # open periods: date of the source data
    )


def build_universe(periods: pd.DataFrame, signal_dates: pd.Series) -> pd.DataFrame:
    """One row per member per week: who was in the index on each signal date."""
    pairs = pd.DataFrame({"signal_date": signal_dates}).merge(
        periods[["period_id", "ticker", "start_date", "end_date"]], how="cross")
    is_member = (
        (pairs["start_date"] <= pairs["signal_date"])
        & (pairs["end_date"].isna() | (pairs["signal_date"] < pairs["end_date"]))
    )
    return (pairs.loc[is_member, ["signal_date", "period_id", "ticker"]]
            .sort_values(["signal_date", "ticker"], ignore_index=True))


def check_against_snapshots(universe: pd.DataFrame, snapshots: pd.Series) -> None:
    """The source's two files must give the same members on every signal date."""
    for signal_date, weekly in universe.groupby("signal_date"):
        snapshot_members = set(snapshots.loc[:signal_date].iloc[-1])
        difference = snapshot_members ^ set(weekly["ticker"])
        if difference:
            raise DataCheckError(
                f"Membership files disagree on {signal_date.date()}: {sorted(difference)}")


def build_membership(signal_dates: pd.Series, refresh: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build, check and save the membership periods and the weekly universe."""
    source_periods = load_source_periods(refresh)
    snapshots = load_snapshots(refresh)
    reviews = load_ticker_reviews()

    second_source = index_constitution.history("sp500")
    check_all_reviewed(find_review_candidates(source_periods, second_source), reviews)

    periods = add_lookup_fields(apply_reviews(source_periods, reviews), snapshots.index.max())
    universe = build_universe(periods, signal_dates)
    check_universe(universe)
    check_against_snapshots(universe, snapshots)

    config.DATA_PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    periods.to_parquet(config.PERIODS_FILE, index=False)
    universe.to_parquet(config.UNIVERSE_FILE, index=False)
    return periods, universe
