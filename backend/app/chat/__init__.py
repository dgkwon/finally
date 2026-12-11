"""LLM chat: structured output, mock mode and the chat flow (PLAN.md §9)."""
from .service import FALLBACK_PREFIX, handle_message, recent_messages

__all__ = ["FALLBACK_PREFIX", "handle_message", "recent_messages"]
