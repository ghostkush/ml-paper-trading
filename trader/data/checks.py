"""Data checks that stop the build when something is wrong with the data."""

# ---- Imports ----------------------------------------------------------------
import pandas as pd

from trader import config


class DataCheckError(Exception):
    """A data check failed. The dataset must not be used until it is fixed."""


def check_universe(universe: pd.DataFrame) -> None:
    """Every week has a plausible member count and no ticker appears twice."""
    repeated = universe[universe.duplicated(["signal_date", "ticker"])]
    if not repeated.empty:
        raise DataCheckError(f"Tickers listed twice in one week: {sorted(repeated['ticker'].unique())}")

    weekly_members = universe.groupby("signal_date").size()
    in_range = weekly_members.between(config.MIN_WEEKLY_MEMBERS, config.MAX_WEEKLY_MEMBERS)
    if not in_range.all():
        raise DataCheckError(
            f"{(~in_range).sum()} weeks outside {config.MIN_WEEKLY_MEMBERS} to "
            f"{config.MAX_WEEKLY_MEMBERS} members, first on {in_range.idxmin().date()}"
        )
