"""Ticker normalisation shared by watchlist routes, the trade function and LLM actions."""
import re

TICKER_RE = re.compile(r"^[A-Z]{1,5}(\.[A-Z]{1,2})?$")


class InvalidTickerError(ValueError):
    """Ticker fails the format check. Routes map it to 400 'Invalid ticker: XYZ'."""

    def __init__(self, raw: str) -> None:
        self.ticker = raw.strip().upper()
        super().__init__(f"Invalid ticker: {self.ticker}")


def normalize_ticker(raw: str) -> str:
    """Trim and uppercase, then validate against PLAN.md §6 (e.g. 'AAPL', 'BRK.B')."""
    sym = raw.strip().upper()
    if not TICKER_RE.fullmatch(sym):
        raise InvalidTickerError(raw)
    return sym
