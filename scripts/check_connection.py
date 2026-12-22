"""
Milestone 1 check: connect to the Alpaca paper account and print its balance.

Run from the project root:
    python -m scripts.check_connection
"""

# ---- Imports ----------------------------------------------------------------
import sys

from alpaca.common.exceptions import APIError
from requests.exceptions import RequestException

from trader.broker import get_trading_client


def mask_account_number(account_number: str) -> str:
    """Show only the last 4 characters, so output is safe to screenshot."""
    return "*" * (len(account_number) - 4) + account_number[-4:]


def print_account_summary(account) -> None:
    """Print the fields that confirm the connection and the paper balance."""
    print("Connected to Alpaca PAPER account")
    print(f"  Account:       {mask_account_number(account.account_number)}")
    print(f"  Status:        {account.status.value}")
    print(f"  Cash:          ${float(account.cash):,.2f}")
    print(f"  Equity:        ${float(account.equity):,.2f}")
    print(f"  Buying power:  ${float(account.buying_power):,.2f}")


def main() -> int:
    try:
        client = get_trading_client()
        account = client.get_account()
    except RuntimeError as error:   # missing keys or paper guard tripped
        print(f"Setup error: {error}")
        return 1
    except APIError as error:       # bad keys, live keys, or Alpaca outage
        print(f"Alpaca rejected the request: {error}")
        print("Check that .env holds PAPER keys (not live) with no extra spaces.")
        return 1
    except RequestException as error:  # no internet, proxy, DNS, timeout
        print(f"Could not reach Alpaca: {error.__class__.__name__}")
        print("Check your internet connection and try again.")
        return 1

    print_account_summary(account)
    return 0


if __name__ == "__main__":
    sys.exit(main())
