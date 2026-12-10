import json

import pytest

from app.chat.schema import RESPONSE_SCHEMA, ParseError, TradeRequest, WatchlistRequest, parse_response


def _objects(schema):
    if schema.get("type") == "object":
        yield schema
        for p in schema["properties"].values():
            yield from _objects(p)
    elif schema.get("type") == "array":
        yield from _objects(schema["items"])


def test_schema_is_strict():
    objs = list(_objects(RESPONSE_SCHEMA))
    assert len(objs) == 3
    for o in objs:
        assert o["additionalProperties"] is False
        assert set(o["required"]) == set(o["properties"])
    assert RESPONSE_SCHEMA["properties"]["trades"]["items"]["properties"]["side"]["enum"] == ["buy", "sell"]
    wl = RESPONSE_SCHEMA["properties"]["watchlist_changes"]["items"]["properties"]["action"]
    assert wl["enum"] == ["add", "remove"]


def test_parse_full_response():
    plan = parse_response(json.dumps({
        "message": "Placing a buy for 5 NVDA",
        "trades": [{"ticker": "NVDA", "side": "buy", "quantity": 5},
                   {"ticker": "tsla", "side": "SELL", "quantity": 0.5}],
        "watchlist_changes": [{"ticker": "PYPL", "action": "add"}],
    }))
    assert plan.message == "Placing a buy for 5 NVDA"
    assert plan.trades == [TradeRequest("NVDA", "buy", 5.0), TradeRequest("tsla", "sell", 0.5)]
    assert plan.watchlist_changes == [WatchlistRequest("PYPL", "add")]


def test_parse_message_only_and_empty_arrays():
    plan = parse_response('{"message": "hi", "trades": [], "watchlist_changes": []}')
    assert (plan.message, plan.trades, plan.watchlist_changes) == ("hi", [], [])


@pytest.mark.parametrize("payload", [
    {"message": "hi"},
    {"message": "hi", "trades": None, "watchlist_changes": None},
    {"message": "hi", "trades": "nope", "watchlist_changes": {}},
])
def test_missing_or_bad_arrays_are_empty(payload):
    plan = parse_response(json.dumps(payload))
    assert plan.trades == [] and plan.watchlist_changes == []


def test_code_fence_is_stripped():
    plan = parse_response('```json\n{"message": "ok", "trades": [], "watchlist_changes": []}\n```')
    assert plan.message == "ok"


def test_malformed_items_are_skipped():
    plan = parse_response(json.dumps({
        "message": "m",
        "trades": [
            {"ticker": "AAPL", "side": "hold", "quantity": 1},
            {"ticker": "AAPL", "side": "buy"},
            {"ticker": "AAPL", "side": "buy", "quantity": "lots"},
            {"ticker": "AAPL", "side": "buy", "quantity": True},
            "AAPL",
            {"ticker": "AAPL", "side": "buy", "quantity": "2"},
        ],
        "watchlist_changes": [{"ticker": "X", "action": "delete"}, {"action": "add"},
                              {"ticker": "PYPL", "action": "remove"}],
    }))
    assert plan.trades == [TradeRequest("AAPL", "buy", 2.0)]
    assert plan.watchlist_changes == [WatchlistRequest("PYPL", "remove")]


@pytest.mark.parametrize("content", [None, "", "   ", "not json", "[1, 2]", '"text"',
                                     '{"trades": []}', '{"message": 5}'])
def test_unusable_output_raises(content):
    with pytest.raises(ParseError):
        parse_response(content)
