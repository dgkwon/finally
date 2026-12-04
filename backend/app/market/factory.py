"""Pick the market data source from the environment (PLAN.md §5)."""
import logging
import os

from .base import MarketDataSource
from .cache import PriceCache

log = logging.getLogger(__name__)
DEFAULT_POLL_SECONDS = 15.0
MIN_POLL_SECONDS = 2.0


def create_market_source(cache: PriceCache) -> MarketDataSource:
    """MASSIVE_API_KEY set and non-empty -> MassiveSource, else the simulator.
    Call after python-dotenv has loaded the project-root .env."""
    api_key = os.getenv("MASSIVE_API_KEY", "").strip()
    if api_key:
        from .massive import MassiveSource  # lazy: a simulator-only run never imports httpx

        try:
            poll = float(os.getenv("MASSIVE_POLL_SECONDS") or DEFAULT_POLL_SECONDS)
        except ValueError:
            log.warning("MASSIVE_POLL_SECONDS is not a number; using %s", DEFAULT_POLL_SECONDS)
            poll = DEFAULT_POLL_SECONDS
        return MassiveSource(cache, api_key=api_key, poll_seconds=max(poll, MIN_POLL_SECONDS))
    from .simulator import SimulatorSource

    return SimulatorSource(cache)
