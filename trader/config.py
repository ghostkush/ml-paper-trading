"""
Central configuration: every path and setting the project uses lives here.

Secrets (API keys) are NOT stored here. They are read from a local .env
file, which is gitignored, so they never enter the repository.
"""

# ---- Imports ----------------------------------------------------------------
import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

# ---- Paths ------------------------------------------------------------------
# Resolves to the repo root because the package is installed in editable
# mode (pip install -e .), so __file__ points at this source file.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = PROJECT_ROOT / ".env"
DATA_DIR = PROJECT_ROOT / "data"
DOCS_DIR = PROJECT_ROOT / "docs"
NOTEBOOKS_DIR = PROJECT_ROOT / "notebooks"

# Downloads are cached in raw/ so rebuilds do not re-download; both folders
# are gitignored and fully reproducible from the pipeline.
DATA_RAW_DIR = DATA_DIR / "raw"
DATA_PROCESSED_DIR = DATA_DIR / "processed"
CALENDAR_FILE = DATA_RAW_DIR / "trading_calendar.parquet"
MEMBERSHIP_RAW_DIR = DATA_RAW_DIR / "membership"
PERIODS_FILE = DATA_PROCESSED_DIR / "membership_periods.parquet"
UNIVERSE_FILE = DATA_PROCESSED_DIR / "universe.parquet"

# Hand-reviewed ticker cases. Committed, unlike everything in data/.
TICKER_REVIEWS_FILE = PROJECT_ROOT / "trader" / "data" / "reference" / "ticker_reviews.csv"

# ---- Research window --------------------------------------------------------
# Fixed dates so the research dataset rebuilds identically (design doc,
# Section 6). Live trading extends beyond this window separately.
DATA_START = date(2016, 1, 1)
DATA_END = date(2026, 12, 31)

# Extra calendar days fetched past DATA_END so the last week in the window
# still has its execution date and the next week's execution date.
CALENDAR_LOOKAHEAD_DAYS = 14

# ---- S&P 500 membership -----------------------------------------------------
# Pinned to one commit, so the source cannot change under us.
MEMBERSHIP_COMMIT = "6dbde3d1160add8a45ce407d226929854229f8c9"
MEMBERSHIP_URL = f"https://raw.githubusercontent.com/fja05680/sp500/{MEMBERSHIP_COMMIT}"
PERIODS_SOURCE_NAME = "S&P 500 Ticker Intervals.csv"
SNAPSHOTS_SOURCE_NAME = "S&P 500 Historical Components.csv"

# The index holds about 503 share classes; a week outside this range means
# the membership data is broken.
MIN_WEEKLY_MEMBERS = 495
MAX_WEEKLY_MEMBERS = 510

# ---- Secrets (loaded from .env, never hardcoded) ----------------------------
load_dotenv(ENV_FILE)

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")

# ---- Trading mode -----------------------------------------------------------
# Deliberately a constant, not an environment variable: switching to live
# trading should require a code change and a commit, never a config tweak.
PAPER_TRADING = True
