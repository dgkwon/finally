"""The real LLM call: LiteLLM -> OpenRouter -> gpt-oss-120b on Cerebras, structured output.

litellm is heavy to import (seconds on Linux, close to a minute on some Windows machines), so it is
imported lazily in a worker thread: app startup, mock mode and unit tests never pay for it, and
the event loop (SSE streams, snapshot task) is never blocked by the import."""
import asyncio
import os
import threading

from .schema import RESPONSE_FORMAT, ChatPlan, parse_response

MODEL = "openrouter/openai/gpt-oss-120b"
EXTRA_BODY = {"provider": {"order": ["cerebras"]}}
TIMEOUT_SECONDS = 30

_litellm = None
_import_lock = threading.Lock()


class LLMUnavailableError(RuntimeError):
    """No API key configured."""


def _import_litellm():
    global _litellm
    with _import_lock:
        if _litellm is None:
            # Use the bundled model cost map rather than fetching it over the network.
            os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
            import litellm
            litellm.suppress_debug_info = True
            _litellm = litellm
    return _litellm


async def preload() -> None:
    """Optional: import litellm in the background at startup so the first chat is fast."""
    await asyncio.to_thread(_import_litellm)


async def _acompletion(**kwargs):
    litellm = _litellm or await asyncio.to_thread(_import_litellm)
    return await litellm.acompletion(**kwargs)


async def call_llm(messages: list[dict]) -> ChatPlan:
    """One structured-output call. Raises on any failure (missing key, network, timeout,
    unparseable output); the caller turns that into the fallback reply."""
    if not os.environ.get("OPENROUTER_API_KEY", "").strip():
        raise LLMUnavailableError("OPENROUTER_API_KEY is not set")
    response = await _acompletion(
        model=MODEL,
        messages=messages,
        response_format=RESPONSE_FORMAT,
        reasoning_effort="low",
        extra_body=EXTRA_BODY,
        timeout=TIMEOUT_SECONDS,
    )
    return parse_response(response.choices[0].message.content)
