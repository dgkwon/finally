"""REST routes (PLAN.md §8). Request models check only types; business rules return 400."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app.chat import handle_message, recent_messages
from app.chat.service import UI_HISTORY_LIMIT
from app.portfolio import TradeError, execute_trade, get_history, get_portfolio
from app.watchlist import (NotOnWatchlistError, WatchlistError, add_to_watchlist,
                           list_watchlist, remove_from_watchlist)

router = APIRouter(prefix="/api")


class TradeRequest(BaseModel):
    ticker: str
    quantity: float
    side: Literal["buy", "sell"]


class WatchlistAddRequest(BaseModel):
    ticker: str


class ChatRequest(BaseModel):
    message: str


def _deps(request: Request):
    s = request.app.state
    return s.db, s.cache, s.market


@router.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@router.get("/portfolio")
async def portfolio(request: Request) -> dict:
    db, cache, _ = _deps(request)
    return get_portfolio(db, cache)


@router.post("/portfolio/trade")
async def trade(body: TradeRequest, request: Request) -> dict:
    db, cache, market = _deps(request)
    try:
        result = await execute_trade(db, cache, market, body.ticker, body.quantity, body.side)
    except TradeError as e:
        raise HTTPException(400, str(e)) from None
    return {"trade": result.to_dict(), "portfolio": get_portfolio(db, cache)}


@router.get("/portfolio/history")
async def portfolio_history(request: Request) -> list[dict]:
    db, _, _ = _deps(request)
    return get_history(db)


@router.get("/watchlist")
async def watchlist(request: Request) -> list[dict]:
    db, cache, _ = _deps(request)
    return list_watchlist(db, cache)


@router.post("/watchlist")
async def watchlist_add(body: WatchlistAddRequest, request: Request) -> dict:
    db, cache, market = _deps(request)
    try:
        return await add_to_watchlist(db, cache, market, body.ticker)
    except WatchlistError as e:
        raise HTTPException(400, str(e)) from None


@router.delete("/watchlist/{ticker}", status_code=204)
async def watchlist_remove(ticker: str, request: Request) -> Response:
    db, _, market = _deps(request)
    try:
        await remove_from_watchlist(db, market, ticker)
    except WatchlistError as e:
        raise HTTPException(400, str(e)) from None
    except NotOnWatchlistError as e:
        raise HTTPException(404, str(e)) from None
    return Response(status_code=204)


@router.post("/chat")
async def chat(body: ChatRequest, request: Request) -> dict:
    db, cache, market = _deps(request)
    return await handle_message(db, cache, market, body.message)


@router.get("/chat/history")
async def chat_history(request: Request) -> list[dict]:
    db, _, _ = _deps(request)
    return recent_messages(db, UI_HISTORY_LIMIT)
