"""A fake Massive API on httpx.MockTransport (never call the real API from tests)."""
import json

import httpx

SNAPS = {
    "AAPL": {"ticker": "AAPL", "lastTrade": {"p": 190.12}, "min": {"c": 190.0}, "day": {"c": 189.9}, "prevDay": {"c": 189.5}},
    "MSFT": {"ticker": "MSFT", "min": {"c": 421.0}, "day": {"c": 420.5}, "prevDay": {"c": 418.0}},          # Starter: no lastTrade
    "NVDA": {"ticker": "NVDA", "lastTrade": {"p": 0}, "min": {"c": 0}, "day": {"c": 0}, "prevDay": {"c": 175.0}},  # just after reset
}
GROUPED = {
    "2026-11-27": [{"T": "AAPL", "o": 188.0, "c": 190.0}, {"T": "MSFT", "o": 419.0, "c": 421.0}, {"T": "NVDA", "o": 176, "c": 177.0}],
    "2026-11-25": [{"T": "AAPL", "o": 187.0, "c": 188.0}, {"T": "MSFT", "o": 417.0, "c": 418.0}],
    "2026-11-30": [{"T": "AAPL", "o": 190.0, "c": 192.0}, {"T": "MSFT", "o": 421.0, "c": 420.0}],
}


class FakeMassive:
    def __init__(self, *, snapshot_status=200, grouped_status=200, fail_with=None):
        self.snapshot_status = snapshot_status
        self.grouped_status = grouped_status
        self.fail_with = fail_with           # None | int status | "network" | "badjson" | ("json", body)
        self.calls: list[str] = []
        self.requests: list[httpx.Request] = []
        self.snaps = {k: dict(v) for k, v in SNAPS.items()}
        self.grouped = {k: list(v) for k, v in GROUPED.items()}

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request.url.path)
        self.requests.append(request)
        assert request.headers["authorization"] == "Bearer test-key"
        assert "apiKey" not in request.url.params
        if self.fail_with == "network":
            raise httpx.ConnectError("boom", request=request)
        if self.fail_with == "badjson":
            return httpx.Response(200, content=b"not json")
        if isinstance(self.fail_with, tuple):            # valid JSON, wrong shape
            return httpx.Response(200, content=json.dumps(self.fail_with[1]).encode(),
                                  headers={"content-type": "application/json"})
        if isinstance(self.fail_with, int):
            return httpx.Response(self.fail_with, json={"status": "ERROR", "error": "x"})
        path = request.url.path
        if path == "/v2/snapshot/locale/us/markets/stocks/tickers":
            if self.snapshot_status != 200:
                return httpx.Response(self.snapshot_status, json={"status": "ERROR", "error": "NOT_AUTHORIZED"})
            wanted = request.url.params["tickers"].split(",")
            assert wanted and all(wanted)
            return httpx.Response(200, json={"status": "OK", "tickers": [self.snaps[t] for t in wanted if t in self.snaps]})
        if path.startswith("/v2/aggs/grouped/"):
            if self.grouped_status != 200:
                return httpx.Response(self.grouped_status, json={"status": "ERROR", "error": "x"})
            day = path.rsplit("/", 1)[1]
            return httpx.Response(200, json={"status": "OK", "results": self.grouped.get(day, [])})
        return httpx.Response(404, json={"status": "NOT_FOUND"})

    def client(self) -> httpx.AsyncClient:
        from app.market.massive_api import make_client
        return make_client("test-key", transport=httpx.MockTransport(self.handler))
