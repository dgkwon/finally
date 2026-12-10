"""LLM chat: structured-output assistant that can trade and manage the watchlist (PLAN.md §9)."""
from .prompt import AI_UNAVAILABLE_MESSAGE, AI_UNAVAILABLE_PREFIX
from .router import router
from .service import chat_history, handle_chat, preload_llm

__all__ = [
    "AI_UNAVAILABLE_MESSAGE", "AI_UNAVAILABLE_PREFIX", "chat_history", "handle_chat", "preload_llm",
    "router",
]
