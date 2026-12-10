"""/api/portfolio, /api/portfolio/trade, /api/portfolio/history (PLAN §8)."""
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app import services

router = APIRouter(prefix="/api/portfolio", tags=["portfolio"])


class TradeRequest(BaseModel):
    # Types only: ticker and quantity rules are checked in the service and return 400.
    ticker: str
    quantity: float
    side: Literal["buy", "sell"]


@router.get("")
async def get_portfolio(request: Request) -> dict:
    return services.get_portfolio(request.app.state.cache)


@router.post("/trade")
async def trade(body: TradeRequest, request: Request) -> dict:
    state = request.app.state
    try:
        result = await services.execute_trade(
            body.ticker, body.quantity, body.side, cache=state.cache, market=state.market)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.detail) from None
    return {"trade": result, "portfolio": services.get_portfolio(state.cache)}


@router.get("/history")
async def history() -> list[dict]:
    return services.list_history()
