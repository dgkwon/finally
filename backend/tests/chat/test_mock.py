import pytest

from app.chat.mock import DEFAULT_REPLY, mock_plan
from app.chat.schema import TradeRequest, WatchlistRequest


@pytest.mark.parametrize("msg, reply, trade", [
    ("buy 5 AAPL", "Mock: buying 5 AAPL", TradeRequest("AAPL", "buy", 5.0)),
    ("  BUY 0.5 aapl  ", "Mock: buying 0.5 AAPL", TradeRequest("aapl", "buy", 0.5)),
    ("Buy 10 brk.b", "Mock: buying 10 BRK.B", TradeRequest("brk.b", "buy", 10.0)),
    ("sell 1 NFLX", "Mock: selling 1 NFLX", TradeRequest("NFLX", "sell", 1.0)),
    ("sell 2.25 tsla", "Mock: selling 2.25 TSLA", TradeRequest("tsla", "sell", 2.25)),
])
def test_trade_patterns(msg, reply, trade):
    plan = mock_plan(msg)
    assert plan.message == reply
    assert plan.trades == [trade]
    assert plan.watchlist_changes == []


@pytest.mark.parametrize("msg, reply, change", [
    ("add pypl", "Mock: adding PYPL to watchlist", WatchlistRequest("pypl", "add")),
    ("Watch AMD", "Mock: adding AMD to watchlist", WatchlistRequest("AMD", "add")),
    ("remove NFLX", "Mock: removing NFLX from watchlist", WatchlistRequest("NFLX", "remove")),
])
def test_watchlist_patterns(msg, reply, change):
    plan = mock_plan(msg)
    assert plan.message == reply
    assert plan.watchlist_changes == [change]
    assert plan.trades == []


@pytest.mark.parametrize("msg", [
    "please don't buy 5 AAPL",
    "buy 5 AAPL now",
    "buy AAPL",
    "buy -5 AAPL",
    "add",
    "hello",
    "",
])
def test_non_matching_messages_do_nothing(msg):
    plan = mock_plan(msg)
    assert plan.message == DEFAULT_REPLY
    assert plan.trades == [] and plan.watchlist_changes == []


def test_invalid_symbol_is_passed_through():
    # Too long for the ticker regex, but the mock hands it on; validation fails it later.
    plan = mock_plan("buy 1 TOOLONGX")
    assert plan.trades == [TradeRequest("TOOLONGX", "buy", 1.0)]
