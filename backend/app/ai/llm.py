"""Thin wrapper around the Anthropic SDK.

Every AI call goes through `complete()`. When no credentials are configured (or the
call fails) the caller-supplied demo function produces the text instead, and the
result is marked mode="demo" so the UI can label it as simulated.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass

import anthropic

from ..config import settings

log = logging.getLogger("relevo.ai")

# Models that accept the server-side refusal fallback parameter.
_FALLBACK_MODELS = {"claude-opus-5-5", "claude-opus-5", "claude-fable-5-2", "claude-fable-5-1", "claude-sonnet-5-5"}
FALLBACK_BETA = "server-side-fallback-2026-07-01"

_client: anthropic.AsyncAnthropic | None = None


def get_client() -> anthropic.AsyncAnthropic:
    global _client
    if _client is None:
        _client = anthropic.AsyncAnthropic(timeout=settings.ai_timeout_seconds, max_retries=1)
    return _client


def clean_text(text: str) -> str:
    """Project rule: no em or en dashes anywhere, AI output included."""
    return text.replace("\u2014", "-").replace("\u2013", "-").strip()


@dataclass
class AIResult:
    text: str
    mode: str  # live|demo
    model: str | None = None
    error: str | None = None


def request_options() -> dict:
    opts: dict = {"model": settings.ai_model, "output_config": {"effort": settings.ai_effort}}
    if settings.ai_model in _FALLBACK_MODELS:
        opts["betas"] = [FALLBACK_BETA]
        opts["fallbacks"] = "default"
    else:
        opts["betas"] = []
    return opts


def error_code(exc: Exception) -> str:
    if isinstance(exc, anthropic.AuthenticationError):
        return "ai.auth"
    if isinstance(exc, anthropic.RateLimitError):
        return "ai.rate_limit"
    if isinstance(exc, anthropic.BadRequestError):
        return "ai.bad_request"
    if isinstance(exc, anthropic.APIStatusError):
        return "ai.api_error"
    if isinstance(exc, anthropic.APIConnectionError):
        return "ai.connection"
    return "ai.unavailable"


async def complete(system: str, prompt: str, demo: Callable[[], str], max_tokens: int = 4000) -> AIResult:
    if not settings.ai_live:
        return AIResult(text=clean_text(demo()), mode="demo")
    try:
        response = await get_client().beta.messages.create(
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            **request_options(),
        )
    except Exception as exc:  # network, auth, quota: degrade to the labelled template
        code = error_code(exc)
        log.warning("AI call failed (%s): %s", code, exc)
        return AIResult(text=clean_text(demo()), mode="demo", error=code)

    if response.stop_reason == "refusal":
        return AIResult(text=clean_text(demo()), mode="demo", error="ai.refusal")
    text = "".join(block.text for block in response.content if block.type == "text")
    if not text.strip():
        return AIResult(text=clean_text(demo()), mode="demo", error="ai.empty")
    return AIResult(text=clean_text(text), mode="live", model=response.model)


def ai_status() -> dict:
    return {
        "mode": "live" if settings.ai_live else "demo",
        "setting": settings.ai_mode_setting,
        "model": settings.ai_model if settings.ai_live else None,
    }
