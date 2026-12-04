"""The per-ticker cache entry."""
from dataclasses import dataclass


@dataclass(slots=True)
class PriceEntry:
    ticker: str
    price: float
    previous_price: float  # price before the last real update
    session_open: float    # baseline for change_pct (sim seed price / Massive previous close)
    timestamp: float       # Unix seconds of the last real update

    @property
    def direction(self) -> str:
        if self.price > self.previous_price:
            return "up"
        if self.price < self.previous_price:
            return "down"
        return "flat"

    @property
    def change_pct(self) -> float:
        if not self.session_open:
            return 0.0
        return (self.price - self.session_open) / self.session_open * 100

    def to_dict(self) -> dict:
        """Exact SSE item shape from PLAN.md §8."""
        return {
            "ticker": self.ticker,
            "price": self.price,
            "previous_price": self.previous_price,
            "session_open": self.session_open,
            "change_pct": self.change_pct,
            "direction": self.direction,
            "timestamp": self.timestamp,
        }
