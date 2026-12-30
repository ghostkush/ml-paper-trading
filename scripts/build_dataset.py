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

from alpaca.common.exceptions import APIError
from requests.exceptions import RequestException

from trader.data.calendar import load_weekly_schedule


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Rebuild the research dataset.")
    parser.add_argument("--refresh", action="store_true",
                        help="download all source data again instead of using the cache")
    return parser.parse_args()


def build_calendar(refresh: bool) -> None:
    """Step 1: trading calendar and weekly signal/execution schedule."""
    schedule = load_weekly_schedule(refresh)
    first, last = schedule["signal_date"].iloc[[0, -1]].dt.date
    print(f"  {len(schedule)} weeks, signal dates {first} to {last}")


def main() -> int:
    args = parse_args()
    try:
        print("Step 1: trading calendar")
        build_calendar(args.refresh)
    except RuntimeError as error:     # missing keys or paper guard tripped
        print(f"Setup error: {error}")
        return 1
    except APIError as error:
        print(f"Alpaca rejected the request: {error}")
        return 1
    except RequestException as error:
        print(f"Could not reach Alpaca: {error.__class__.__name__}")
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
