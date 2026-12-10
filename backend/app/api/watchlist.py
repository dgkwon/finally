"""/api/watchlist GET/POST and DELETE /api/watchlist/{ticker} (PLAN §8)."""
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from app import services

router = APIRouter(prefix="/api/watchlist", tags=["watchlist"])


class AddRequest(BaseModel):
    ticker: str


@router.get("")
async def list_watchlist(request: Request) -> list[dict]:
    return services.list_watchlist(request.app.state.cache)


@router.post("")
async def add(body: AddRequest, request: Request) -> dict:
    state = request.app.state
    try:
        return await services.add_watchlist_ticker(
            body.ticker, cache=state.cache, market=state.market)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.detail) from None


@router.delete("/{ticker}", status_code=204)
async def remove(ticker: str, request: Request) -> Response:
    state = request.app.state
    try:
        await services.remove_watchlist_ticker(ticker, cache=state.cache, market=state.market)
    except services.ServiceError as e:
        raise HTTPException(e.status_code, e.detail) from None
    return Response(status_code=204)
