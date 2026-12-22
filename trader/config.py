"""
Central configuration: every path and setting the project uses lives here.

Secrets (API keys) are NOT stored here. They are read from a local .env
file, which is gitignored, so they never enter the repository.
"""

# ---- Imports ----------------------------------------------------------------
import os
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

# ---- Secrets (loaded from .env, never hardcoded) ----------------------------
load_dotenv(ENV_FILE)

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")

# ---- Trading mode -----------------------------------------------------------
# Deliberately a constant, not an environment variable: switching to live
# trading should require a code change and a commit, never a config tweak.
PAPER_TRADING = True
