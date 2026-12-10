"""POST /api/chat and GET /api/chat/history (PLAN.md §8)."""
from fastapi import APIRouter, Request
from pydantic import BaseModel

from .service import chat_history, handle_chat

router = APIRouter(prefix="/api/chat", tags=["chat"])

HISTORY_LIMIT = 100


class ChatRequest(BaseModel):
    message: str


@router.post("")
async def post_chat(body: ChatRequest, request: Request) -> dict:
    state = request.app.state
    return await handle_chat(body.message, cache=state.cache, market=state.market)


@router.get("/history")
def get_history() -> list[dict]:
    return chat_history(HISTORY_LIMIT)
