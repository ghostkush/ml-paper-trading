"""
One command to rebuild the research dataset (Milestone 3).

Run from the project root:
    python scripts/build_dataset.py            # reuse cached downloads
    python scripts/build_dataset.py --refresh  # download everything again

Steps are added here as each part of the pipeline is built.
"""

# ---- Imports ----------------------------------------------------------------
import argparse
import sys

import pandas as pd
from alpaca.common.exceptions import APIError
from requests.exceptions import RequestException

from trader.data.calendar import load_weekly_schedule
from trader.data.checks import DataCheckError
from trader.data.membership import build_membership


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rebuild the research dataset.")
    parser.add_argument("--refresh", action="store_true",
                        help="download all source data again instead of using the cache")
    return parser.parse_args()


def build_calendar(refresh: bool) -> pd.DataFrame:
    """Step 1: trading calendar and weekly signal/execution schedule."""
    schedule = load_weekly_schedule(refresh)
    first, last = schedule["signal_date"].iloc[[0, -1]].dt.date
    print(f"  {len(schedule)} weeks, signal dates {first} to {last}")
    return schedule


def build_universe_step(schedule: pd.DataFrame, refresh: bool) -> None:
    """Step 2: who was in the S&P 500 on each signal date."""
    periods, universe = build_membership(schedule["signal_date"], refresh)
    weekly_members = universe.groupby("signal_date").size()
    print(f"  {len(periods)} membership periods, {periods['ticker'].nunique()} tickers")
    print(f"  {len(universe):,} member-weeks, {weekly_members.min()} to {weekly_members.max()} members a week")
    print("  Checks passed: ticker reviews, member counts, duplicates, snapshot match")


def main() -> int:
    args = parse_args()
    try:
        print("Step 1: trading calendar")
        schedule = build_calendar(args.refresh)
        print("Step 2: S&P 500 universe")
        build_universe_step(schedule, args.refresh)
    except RuntimeError as error:     # missing keys or paper guard tripped
        print(f"Setup error: {error}")
        return 1
    except APIError as error:
        print(f"Alpaca rejected the request: {error}")
        return 1
    except RequestException as error:
        print(f"Download failed: {error.__class__.__name__}")
        return 1
    except DataCheckError as error:
        print(f"Data check failed: {error}")
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
