"""GET /api/stream/prices: one batched SSE event with every priced ticker every ~500 ms."""
import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from .cache import PriceCache

router = APIRouter()
PUSH_INTERVAL = 0.5
RETRY_MS = 1000


async def price_events(cache: PriceCache, is_disconnected: Callable[[], Awaitable[bool]],
                       interval: float = PUSH_INTERVAL) -> AsyncIterator[str]:
    """SSE frames: a retry hint, then one unnamed data event per interval with every priced ticker."""
    yield f"retry: {RETRY_MS}\n\n"
    while not await is_disconnected():
        yield f"data: {json.dumps(cache.snapshot(), separators=(',', ':'))}\n\n"
        await asyncio.sleep(interval)


@router.get("/api/stream/prices")
async def stream_prices(request: Request) -> StreamingResponse:
    return StreamingResponse(
        price_events(request.app.state.cache, request.is_disconnected),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive", "X-Accel-Buffering": "no"},
    )
