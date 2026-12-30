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

# ---- Research window --------------------------------------------------------
# Fixed dates so the research dataset rebuilds identically (design doc,
# Section 6). Live trading extends beyond this window separately.
DATA_START = date(2016, 1, 1)
DATA_END = date(2026, 12, 31)

# Extra calendar days fetched past DATA_END so the last week in the window
# still has its execution date and the next week's execution date.
CALENDAR_LOOKAHEAD_DAYS = 14

# ---- Secrets (loaded from .env, never hardcoded) ----------------------------
load_dotenv(ENV_FILE)

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")

# ---- Trading mode -----------------------------------------------------------
# Deliberately a constant, not an environment variable: switching to live
# trading should require a code change and a commit, never a config tweak.
PAPER_TRADING = True
